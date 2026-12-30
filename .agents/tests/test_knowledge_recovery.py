"""Recovery regressions; no real runner attestation."""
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

_SHARED_G1_BUILD = None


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
            self.assertEqual(inspect()["status"],"failed")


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

# CR-010 legacy-owner and sessionless inventory policy vectors.
from inventory_cr010_vectors import LegacyOwnerHistoricalTests  # noqa: E402

# Generic default-v6 admission-refusal vectors (transferred from the retired Harness admission suite).
import copy  # noqa: E402
import test_knowledge_core as core_admission  # noqa: E402


class DefaultV6AdmissionRefusalTests(core_admission.DefaultV6AdmissionFixture):
    """Unprofiled default v6: reproducible pre-spawn refusals publish only the original BLOCKED edge and
    any unobserved execution evidence makes the refusal uncertain. Real observation reader, state lock,
    decision verification and CAS publication run; upstream approved intent and history are stubbed."""

    def accepted_implementation(self):
        """The first IMPLEMENTATION dispatch is settled as accepted, entered by history entry 1."""
        self.change_phase("IMPLEMENTATION", "implementer")
        self.record("I1", "accepted")
        self.records[-1][0]["entry_sequence"] = 1

    def retry_refusal(self, *, blocker=False):
        """A second IMPLEMENTATION dispatch in a slot whose first one was accepted has no predecessor to
        retry: `retry_predecessor_invalid` is reproducible before and after the state is repaired."""
        self.accepted_implementation()
        if blocker:
            self.record_blocker()
        request = self.request("I2")
        state = self.state()
        proposal = recovery.admission_refusal(self.root, state, request)
        self.assertEqual(proposal["code"], "retry_predecessor_invalid")
        return request, state, proposal, self.store("admission-refusal", proposal)

    def state_bytes(self):
        return (self.root / core_admission.STATE_REF).read_bytes()

    def test_p1_v007_blocked_refusal_resumes_without_charging_and_refusal_persists(self):
        request, before, proposal, ref = self.retry_refusal(blocker=True)
        transition = self.decision("blocked", "BLOCKED", [ref], admission_refusal=ref)
        self.assertEqual(self.stage_publish(transition)["current_state"], "BLOCKED")
        self.assertEqual(self.knowledge()["boundary_history"], self.knowledge(before)["boundary_history"])
        self.assertEqual(self.state()["testing"]["cycle"], before["testing"]["cycle"])
        self.assertIsNone(self.knowledge().get("outstanding_boundary"))
        resume = self.decision("resume_implementation", "IMPLEMENTATION", [ref])
        resumed = self.stage_publish(resume)
        self.assertEqual(resumed["current_state"], "IMPLEMENTATION")
        self.assertEqual(self.state()["testing"]["cycle"], before["testing"]["cycle"],
                         "resuming from BLOCKED must not open a new cycle")
        self.assertNotIn("warnings", resumed)
        self.assertEqual(self.knowledge()["boundary_history"], self.knowledge(before)["boundary_history"])
        self.assert_code("retry_predecessor_invalid", self.prepare, "I2")

    def test_p1_v007_testing_has_no_admission_refusal_and_resumes_after_an_operational_blocker(self):
        # TESTING is never an admission-refusal stage: it stops only through a real operational blocker.
        self.record_blocker()
        state = self.state()
        with self.assertRaisesRegex(CheckError, "^Admission refusal requires"):
            recovery.admission_refusal(self.root, state, self.request("T3"))
        diagnostic = self.store("operational-diagnostic", {"observed": "fixture runner unavailable"})
        knowledge = self.knowledge(state)
        proof = self.store("operational-proof", {
            "contract": "knowledge-core-operational-blocker/v1", "workflow_id": core_admission.WORKFLOW,
            "from_state": "TESTING", "classification": "environment_or_tooling",
            "reason": state["execution"]["blocker"]["reason"], "state_sha256": digest_bytes(self.state_bytes()),
            "history_digest": canonical_digest(state["history"]), "intent": knowledge["intent"],
            "boundary_history_digest": canonical_digest(knowledge["boundary_history"]),
            "diagnostic": diagnostic})
        blocked = self.decision("testing_blocked", "BLOCKED", [proof, diagnostic], operational_blocker=proof)
        self.assertEqual(self.stage_publish(blocked)["current_state"], "BLOCKED")
        resumed = self.stage_publish(self.decision("resume_testing", "TESTING", [proof, diagnostic]))
        self.assertEqual(resumed["current_state"], "TESTING")
        self.assertEqual(self.state()["testing"]["cycle"], state["testing"]["cycle"])

    def test_p1_v007_uncertainty_precedes_refusal(self):
        request, state, proposal, ref = self.retry_refusal()
        before = self.state_bytes()
        # The proposal itself is excluded from observation.
        self.assertEqual(recovery.verify_admission_refusal(self.root, state, ref, {}), proposal)
        for contract in ("knowledge-core-native-admission/v1", "knowledge-core-claim-rejection/v1",
                         "knowledge-core-admission-refusal/v1"):
            with self.subTest(contract=contract):
                uncertain = self.store("fixture-uncertain", {"contract": contract, "dispatch_id": "I2"})
                try:
                    self.assert_code("core_admission_uncertain", recovery.verify_admission_refusal,
                                     self.root, state, ref, {})
                finally:
                    (self.root / uncertain["ref"]).unlink()
        (self.root / "src.py").write_text("new bytes\n", encoding="utf-8")
        self.assert_code("core_admission_uncertain", recovery.verify_admission_refusal, self.root, state, ref, {})
        self.assertEqual(self.state_bytes(), before)

    def test_p1_v007_state_and_evidence_uncertainty_matrix(self):
        request, state, proposal, ref = self.retry_refusal()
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
                                                            "boundary": request["dispatch"], "dispatch_id": "I2"})
                try:
                    self.assert_code("core_admission_uncertain", recovery.verify_admission_refusal,
                                     self.root, state, ref, {})
                finally:
                    (self.root / evidence["ref"]).unlink()
        for relative, raw in ((core_admission.PREFIX + "core-parent-live.json", b"{}"),
                              (core_admission.PREFIX + "I2-unparseable.json", b"{bad")):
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
        # With no accepted predecessor the second dispatch is simply admitted, so the refusal is stale.
        self.records.clear()
        with self.assertRaisesRegex(CheckError, "not reproducible"):
            recovery.verify_admission_refusal(self.root, state, ref, {})
        self.assertEqual(self.state_bytes(), before)

    def test_p1_v007_refusal_evidence_cannot_publish_a_success_event_or_mix_recovery_resolution(self):
        request, state, proposal, ref = self.retry_refusal(blocker=True)
        before = self.state_bytes()
        for decision in (self.decision("implementation_ready", "TESTING", [ref], admission_refusal=ref),
                         self.decision("blocked", "BLOCKED", [ref],
                                       admission_refusal=ref, recovery_resolution=ref)):
            with self.assertRaises(CheckError):
                self.stage_publish(decision)
            self.assertEqual(self.state_bytes(), before)
        exact = self.decision("blocked", "BLOCKED", [ref], admission_refusal=ref)
        self.assertEqual(self.stage_publish(exact)["current_state"], "BLOCKED")

    def test_p1_v007_publication_refuses_changed_evidence_and_retains_state(self):
        # Focused CAS fixture: upstream context/history validation is stubbed, but evidence
        # observation, state lock and transition publish are real.
        self.accepted_implementation()
        self.record_blocker()
        before = self.state_bytes()
        state = self.state()
        request = self.request("I2")
        proposal = recovery.admission_refusal(self.root, state, request)
        obs = self.store("admission-observation", {"contract": "knowledge-core-admission-observation/v1",
                                                   "observation": proposal["observation"]})
        proposal["observation_pointer"] = obs
        ref = self.store("admission-refusal", proposal)
        decision = self.decision("blocked", "BLOCKED", [ref], admission_refusal=ref)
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
                self.store("fixture-new-evidence", {"contract": contract, "dispatch_id": "I2"})
                try:
                    self.assert_code("core_admission_uncertain", self.stage_publish, decision)
                finally:
                    cleanup()
        for name in ("core-parent-live.json", "core-delegated-writer-live.json",
                     "I2-unparseable.json"):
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
    """Phase 2 PRE (VP-006/VP-007, REQ-003/REQ-004): non-delivery or a replacement claim retires only the
    exact attempt, an integrated effect keeps its Git bytes, only a real integrated failure is debt,
    empty deltas settle without a commit, and remediation is user-approved. Drives the real host dispatcher."""

    PREPARE_DEBT = False

    @staticmethod
    def git_run(path, *args):
        return subprocess.run(["git", *args], cwd=path, capture_output=True, text=True,
                              encoding="utf-8", check=True).stdout.strip()

    def fixture(self, *, change, integrate, capture="armed_pre_implement_testing", **drive_options):
        return self.drive(self.base(capture), change=change, integrate=integrate, **drive_options)

    def base(self, capture="armed_implementation"):
        from test_runtime_state_publication import (
            OperationsHost, armed_operations_fixture, require_operations_module)
        operations = require_operations_module(self)
        root, workflow, state_ref = armed_operations_fixture(self, capture)
        return {"operations": operations, "root": root, "workflow": workflow, "state_ref": state_ref,
                "host": OperationsHost(root), "git": self.git_run, "revisions": {}, "round": 0}

    def claim_armed(self, base):
        """Claim the currently armed boundary; nothing is admitted or started."""
        from test_runtime_state_publication import claim_open_attempt
        opened = claim_open_attempt(self, base["operations"], base["root"], base["workflow"],
                                    base["state_ref"], host=base["host"])
        return {**base, "attempt_id": opened["attempt_id"], "boundary": opened["boundary"],
                "payload": opened["payload"], "workspace": opened["response"]["result"]["workspace"],
                "reservation": opened["reservation"], "result": opened["response"]["result"]}

    def drive(self, base, *, change, integrate, content=b"p2 integrated pre tester bytes\n"):
        """Run one native attempt of the currently armed boundary to a frozen terminal snapshot."""
        return self.finish_attempt(self.start_attempt(self.claim_armed(base)),
                                   change=change, integrate=integrate, content=content)

    def start_attempt(self, claimed):
        """Admit and natively start an already claimed attempt."""
        from test_runtime_state_publication import drive_omp_hook, pointer_file
        root, workflow, boundary, git = (claimed[key] for key in ("root", "workflow", "boundary", "git"))
        round_no = claimed["round"] + 1
        sessions = tempfile.TemporaryDirectory()
        self.addCleanup(sessions.cleanup)
        main_session = Path(sessions.name) / "main.jsonl"
        child_session = Path(sessions.name) / "child.jsonl"
        for path in (main_session, child_session):
            path.write_text("{}\n", encoding="utf-8")
        call_id = f"p2-call-{round_no}"
        pointer_file(
            root, lifecycle.lifecycle_ref(workflow, claimed["payload"]["boundary"], "admitted"),
            {"contract": "knowledge-core-native-admission/v1", "workflow_id": workflow,
             "boundary": claimed["payload"]["boundary"], "claim": claimed["payload"]["claim"],
             "dispatch_id": boundary["dispatch_id"], "role": boundary["role"],
             "state": boundary["state"], "attempt_id": boundary["attempt_id"],
             "tool_call_id": call_id, "index": 0})
        lifecycle_event = {"parentToolCallId": call_id, "index": 0, "agent": boundary["role"],
                           "id": f"p2-child-{round_no}", "sessionFile": str(child_session)}
        started = drive_omp_hook(root, main_session, lifecycle={**lifecycle_event, "status": "started"})
        self.assertTrue(started["handled"], started)

        workspace = claimed["workspace"]
        self.assertIsInstance(workspace, str, "fixture must open a writer workspace")
        base_oid = git(workspace, "rev-parse", "HEAD")
        record = {"attempt_id": claimed["attempt_id"], "path": workspace,
                  "branch_ref": git(workspace, "symbolic-ref", "-q", "HEAD"),
                  "target_ref": git(root, "symbolic-ref", "-q", "HEAD"), "base_oid": base_oid}
        return {**claimed, "round": round_no, "base_oid": base_oid, "record": record,
                "changed_path": boundary["allowed_paths"][0], "main_session": main_session,
                "lifecycle_event": lifecycle_event}

    def finish_attempt(self, started, *, change, integrate, content):
        """Natively complete a started attempt to a frozen snapshot, optionally integrated."""
        from test_runtime_state_publication import drive_omp_hook
        import knowledge_snapshot
        root = started["root"]
        if change:
            target = Path(started["workspace"]) / started["changed_path"]
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(content)
        finished = drive_omp_hook(root, started["main_session"],
                                  lifecycle={**started["lifecycle_event"], "status": "completed"})
        self.assertTrue(finished["handled"], finished)
        snapshot = knowledge_snapshot.freeze(root, started["record"])["snapshot"]
        ctx = {**started, "snapshot": snapshot}
        if integrate:
            response = self.submit(ctx, f"integrate-{ctx['round']}", "reconcile-snapshot", {
                "attempt_id": ctx["attempt_id"], "oid": snapshot["oid"],
                "expected_old_oid": ctx["base_oid"], "decision": "integrate"})
            self.assertEqual(response["result"]["disposition"], "integrated")
        return ctx

    def replacement(self, ctx, paths=None):
        """core-prepare under a new dispatch ID plus the stored claim record; nothing is submitted."""
        from test_runtime_state_publication import pointer_file
        try:
            request = self.arm_request(ctx, list(ctx["boundary"]["allowed_paths"]) if paths is None else paths)
        except CheckError as error:
            self.fail(f"replacement behavior missing: core-prepare refused with {error.code}: {error}")
        boundary = json.loads((ctx["root"] / request["boundary"]["ref"]).read_text(encoding="utf-8"))
        claim = pointer_file(
            ctx["root"], f".agents/orchestration/runtime/{ctx['workflow']}-evidence/"
            f"s3-claim-{boundary['dispatch_id']}.json",
            {"contract": core.CLAIM, "workflow_id": ctx["workflow"], "boundary": request["boundary"],
             "dispatch_id": boundary["dispatch_id"], "intent_digest": boundary["intent_digest"]})
        return {"boundary": request["boundary"], "claim": claim}

    def claim_replacement(self, ctx, name, payload):
        """Submit `claim` directly over the held claim: no arm, non-delivery or terminal first."""
        response = self.submit(ctx, name, "claim", payload)
        self.assertEqual(response["result"]["outcome"], "claimed")
        boundary = json.loads((ctx["root"] / payload["boundary"]["ref"]).read_text(encoding="utf-8"))
        return {**ctx, "attempt_id": response["result"]["attempt_id"], "boundary": boundary,
                "payload": payload, "workspace": response["result"]["workspace"], "result": response["result"]}

    def resolution(self, ctx, dispatch_id):
        entries = [json.loads((ctx["root"] / ptr["ref"]).read_text(encoding="utf-8"))
                   for ptr in self.knowledge(ctx)["boundary_history"]]
        matching = [entry for entry in entries if entry["dispatch_id"] == dispatch_id]
        self.assertEqual(len(matching), 1, "the closed attempt needs exactly one resolution")
        return matching[0]

    def assert_not_delivered(self, ctx):
        """The closed attempt of `ctx`: its resolution carries no return, acceptance or receipt."""
        resolution = self.resolution(ctx, ctx["boundary"]["dispatch_id"])
        self.assertEqual(
            {key: resolution[key] for key in ("outcome", "return", "acceptance", "receipt")},
            {"outcome": "not_delivered", "return": None, "acceptance": None, "receipt": None})
        self.assertEqual(self.view(ctx)[1]["delivery"], "not_delivered")

    def assert_replaced(self, old, new, *, git_status):
        view, entry = self.view(old)
        self.assertEqual(entry["status"], git_status)
        self.assert_not_delivered(old)
        self.assertEqual(self.debt_blockers(view), [], "a missing return is not debt")
        self.assertEqual(view["outstanding_attempt_ids"], [new["attempt_id"]])
        self.assertEqual(self.knowledge(old)["dispatch_claim"], new["payload"]["claim"])
        self.assertEqual(new["boundary"]["attempt"], old["boundary"]["attempt"] + 1,
                         "the replaced claimed attempt stays charged")
        self.assertNotEqual(new["boundary"]["baseline"], old["boundary"]["baseline"])
        self.assertNotEqual(new["workspace"], old["workspace"])
        self.assertTrue(Path(old["workspace"]).is_dir(), "a replaced workspace is not deleted")
        head = old["git"](old["root"], "rev-parse", "HEAD")
        self.assertEqual(old["git"](new["workspace"], "rev-parse", "HEAD"), head,
                         "the replacement starts from the current HEAD")

    def test_s3_replace_before_integration(self):
        from test_runtime_state_publication import pointer_file
        first = self.start_attempt(self.claim_armed(self.base()))
        root, changed = first["root"], first["changed_path"]
        head = first["git"](root, "rev-parse", "HEAD")
        original = SessionlessAttemptLifecycleTests._path_bytes(root / changed)
        delta = Path(first["workspace"]) / changed
        delta.parent.mkdir(parents=True, exist_ok=True)
        delta.write_bytes(b"s3 unfinished delta\n")

        # Missing terminal: another work is refused, the same work replaces the claim in one CAS.
        # Same slot, phase and role; only the scope differs. core-prepare already refuses it.
        state_path = root / first["state_ref"]
        before = state_path.read_bytes()
        with self.assertRaises(CheckError) as busy:
            self.arm_request(first, [])
        self.assertEqual(busy.exception.code, "slot_busy")
        self.assertEqual(state_path.read_bytes(), before)
        payload = self.replacement(first)
        # A hand-altered boundary that skipped core-prepare is still refused at claim.
        forged = json.loads((root / payload["boundary"]["ref"]).read_text(encoding="utf-8"))
        forged["allowed_paths"] = []
        folder = f".agents/orchestration/runtime/{first['workflow']}-evidence/"
        forged_ref = pointer_file(root, folder + "s3-other-work-boundary.json", forged)
        claim = json.loads((root / payload["claim"]["ref"]).read_text(encoding="utf-8"))
        self.refused(first, "other-work", "claim", {"boundary": forged_ref, "claim": pointer_file(
            root, folder + "s3-other-work-claim.json", {**claim, "boundary": forged_ref})}, recorded=True)
        self.assertIn("claim", self.view(first)[0]["allowed_actions"])
        sequence = self.knowledge(first)["publication_seq"]
        second = self.claim_replacement(first, "replace-unterminated", payload)
        self.assertEqual(self.knowledge(first)["publication_seq"], sequence + 1, "one CAS, not two")
        self.assert_replaced(first, second, git_status="rejected")
        self.assertEqual(delta.read_bytes(), b"s3 unfinished delta\n")
        self.assertNotEqual(SessionlessAttemptLifecycleTests._path_bytes(Path(second["workspace"]) / changed),
                            b"s3 unfinished delta\n", "the old delta is not imported")
        self.assertEqual(first["git"](root, "rev-parse", "HEAD"), head)
        self.assertEqual(SessionlessAttemptLifecycleTests._path_bytes(root / changed), original)

        # Terminal with a bad return: refused, then replaced the same way.
        second = self.finish_attempt(self.start_attempt(second), change=True, integrate=False,
                                     content=b"s3 badly returned delta\n")
        self.refused(second, "bad-return", "finalize-return",
                     self.return_request(second, dispatch_id="s3-foreign-dispatch"), recorded=True)
        third = self.claim_replacement(second, "replace-bad-return", self.replacement(second))
        self.assert_replaced(second, third, git_status="rejected")
        self.assertEqual(first["git"](root, "rev-parse", "HEAD"), head)
        self.assertEqual(SessionlessAttemptLifecycleTests._path_bytes(root / changed), original)

    def test_s3_replace_after_integration(self):
        old = self.fixture(change=True, integrate=True, capture="armed_implementation")
        root, changed = old["root"], old["changed_path"]
        head = old["git"](root, "rev-parse", "HEAD")
        self.assertEqual(head, old["snapshot"]["oid"])
        content = (root / changed).read_bytes()
        receipt = self.receipt(old)
        self.refused(old, "bad-return", "finalize-return",
                     self.return_request(old, dispatch_id="s3-foreign-dispatch"), recorded=True)

        new = self.claim_replacement(old, "replace-integrated", self.replacement(old))
        self.assert_replaced(old, new, git_status="integrated")
        self.assertEqual(old["git"](root, "rev-parse", "HEAD"), head)
        self.assertEqual((root / changed).read_bytes(), content)
        self.assertEqual(self.receipt(old), receipt, "the integration receipt is kept")
        marker = self.decision(new, "forward-progress probe")
        ready = {"event": "implementation_ready", "target": "TESTING", "decision": marker}
        self.refused(new, "integrated-is-not-a-pass", "transition-publish", ready, recorded=True)
        self.refused(new, "integrated-closes-nothing", "complete", {"completion": marker}, recorded=True)

        new = self.finish_attempt(self.start_attempt(new), change=True, integrate=True,
                                  content=b"s3 replacement bytes\n")
        request, _ = self.accept_delivery(new)
        view, entry = self.view(new)
        self.assertEqual(entry["delivery"], "accepted")
        self.assertEqual(self.debt_blockers(view), [])
        self.publish_testing(new, request["return"])

    def test_s3_replace_ignores_late_callback(self):
        from test_runtime_state_publication import drive_omp_hook
        unadmitted = self.claim_armed(self.base())
        root, workflow, state_ref = (unadmitted[key] for key in ("root", "workflow", "state_ref"))
        started = self.claim_replacement(unadmitted, "replace-unadmitted", self.replacement(unadmitted))
        before = (root / state_ref).read_bytes()
        with self.assertRaises((CheckError, started["operations"].OperationError)):
            host_callback(root, workflow, unadmitted["attempt_id"], {
                "tool_call_id": "s3-never-admitted", "index": 0, "role": unadmitted["boundary"]["role"],
                "status": "admitted"}, reservation=unadmitted["reservation"])
        self.assertEqual((root / state_ref).read_bytes(), before, "a replaced reservation cannot launch")

        started = self.start_attempt(started)
        writer = {"workflow_id": workflow, "attempt_id": started["attempt_id"],
                  "parent_id": started["lifecycle_event"]["id"],
                  "child_id": started["lifecycle_event"]["id"] + ".worker",
                  "parent_tool_call_id": "s3-nested", "allowed_paths": [started["changed_path"]],
                  "status": "reserve"}
        worker_workspace = Path(host_writer(root, writer)["workspace"])
        evidence = root / f".agents/orchestration/runtime/{workflow}-evidence"
        parent_marker = evidence / "core-parent-live.json"
        writer_marker = evidence / "core-delegated-writer-live.json"
        self.assertTrue(parent_marker.is_file() and writer_marker.is_file(), "fixture precondition")

        current = self.claim_replacement(started, "replace-started", self.replacement(started))
        self.assertFalse(parent_marker.exists(), "the replaced parent marker is removed")
        self.assertFalse(writer_marker.exists(), "the replaced delegated marker is removed")
        self.assertTrue(worker_workspace.is_dir() and Path(started["workspace"]).is_dir())
        current = self.start_attempt(current)

        def written():
            return ((root / state_ref).read_bytes(),
                    {path.name: path.read_bytes() for path in evidence.rglob("*") if path.is_file()},
                    current["git"](root, "for-each-ref"))

        before = written()
        session = str(Path(started["lifecycle_event"]["sessionFile"]))
        for label, old, call, child in (
                ("unadmitted", unadmitted, "s3-never-admitted", "s3-ghost"),
                ("started", started, started["lifecycle_event"]["parentToolCallId"],
                 started["lifecycle_event"]["id"])):
            for status in ("started", "completed"):
                with self.subTest(attempt=label, status=status):
                    self.assertEqual(host_callback(root, workflow, old["attempt_id"], {
                        "tool_call_id": call, "index": 0, "role": old["boundary"]["role"],
                        "status": status, "child_id": child, "session_file": session}), {"late": True})
        self.assertEqual(host_writer(root, {**writer, "status": "completed"}), {"late": True})
        # A replaced attempt may not reserve under the replacement's live child: late or refused.
        live = current["lifecycle_event"]["id"]
        try:
            self.assertEqual(host_writer(root, {**writer, "parent_id": live, "child_id": live + ".stale",
                                                "parent_tool_call_id": "s3-stale"}), {"late": True})
        except (CheckError, current["operations"].OperationError):
            pass
        native = drive_omp_hook(root, started["main_session"],
                                lifecycle={**started["lifecycle_event"], "status": "completed"})
        self.assertTrue(native["handled"], native)
        self.assertEqual(written(), before, "late events of a replaced attempt write nothing")

        current = self.finish_attempt(current, change=True, integrate=True,
                                      content=b"replacement implementation\n")
        request, _ = self.accept_delivery(current)
        self.publish_testing(current, request["return"])

    def crash_after_replacement(self):
        """A committed replacement whose marker release never ran: both old marker files are back."""
        started = self.start_attempt(self.claim_armed(self.base()))
        root, workflow = started["root"], started["workflow"]
        host_writer(root, {
            "workflow_id": workflow, "attempt_id": started["attempt_id"],
            "parent_id": started["lifecycle_event"]["id"],
            "child_id": started["lifecycle_event"]["id"] + ".worker",
            "parent_tool_call_id": "s3-nested", "allowed_paths": [started["changed_path"]],
            "status": "reserve"})
        evidence = root / f".agents/orchestration/runtime/{workflow}-evidence"
        markers = {path: path.read_bytes() for path in
                   (evidence / "core-parent-live.json", evidence / "core-delegated-writer-live.json")}
        payload = self.replacement(started)
        current = self.claim_replacement(started, "replace-crashed", payload)
        for path, raw in markers.items():
            path.write_bytes(raw)
        return started, current, payload, markers

    def test_s3_replace_after_crash_successor_runs_to_acceptance(self):
        started, current, payload, markers = self.crash_after_replacement()
        root, workflow, state_ref = (current[key] for key in ("root", "workflow", "state_ref"))
        replayed = self.replay(current, "replace-crashed", "claim", payload)
        self.assertEqual(replayed["result"]["attempt_id"], current["attempt_id"])

        def written():
            return (root / state_ref).read_bytes(), {path: self.marker_bytes(path) for path in markers}

        before = written()
        self.view(current)
        self.assertEqual(host_callback(root, workflow, started["attempt_id"], {
            "tool_call_id": started["lifecycle_event"]["parentToolCallId"], "index": 0,
            "role": started["boundary"]["role"], "status": "completed",
            "child_id": started["lifecycle_event"]["id"],
            "session_file": started["lifecycle_event"]["sessionFile"]}), {"late": True})
        self.assertEqual(written(), before, "read-only calls and late callbacks write nothing")

        current = self.start_attempt(current)
        with self.assertRaises(CheckError, msg="the live successor marker still blocks"):
            core.worktree.require_parent_idle(root, workflow)
        parent, delegated = markers
        live_parent = self.marker_bytes(parent)
        current = self.finish_attempt(current, change=True, integrate=False,
                                      content=b"replacement implementation\n")

        # Second crash: the terminal is committed but the successor's parent marker was never released.
        self.assertFalse(parent.exists(), "fixture precondition: the terminal released the marker")
        parent.write_bytes(live_parent)
        from test_runtime_state_publication import pointer_file
        delegated_ref = delegated.relative_to(root).as_posix()
        child = current["lifecycle_event"]["id"]
        live_writer = {**json.loads(markers[delegated]), "attempt_id": current["attempt_id"],
                       "claim": current["payload"]["claim"], "parent_id": child,
                       "child_id": child + ".worker", "workspace": current["workspace"]}
        pointer_file(root, delegated_ref, live_writer)
        integrate = {"attempt_id": current["attempt_id"], "oid": current["snapshot"]["oid"],
                     "expected_old_oid": current["base_oid"], "decision": "integrate"}
        self.refused(current, "live-delegate", "reconcile-snapshot", integrate, recorded=True)
        self.assertEqual(self.marker_bytes(parent), live_parent)
        delegated.write_bytes(markers[delegated])

        response = self.submit(current, "integrate-successor", "reconcile-snapshot", integrate)
        self.assertEqual(response["result"]["disposition"], "integrated")
        self.assertFalse(parent.exists(), "reconcile releases its own retained parent marker")
        self.assertEqual(self.marker_bytes(delegated), markers[delegated], "only the parent marker is removed")
        request, _ = self.accept_delivery(current)
        self.publish_testing(current, request["return"])
        # The successor never delegates: only the parent slot it acquired must be rid of its stale marker.
        self.assertNotEqual(self.marker_bytes(parent), markers[parent], "the stale marker is removed or replaced")
        self.assertEqual(self.marker_bytes(delegated), markers[delegated], "the remnant stayed throughout")
        self.assertNotIn(delegated.name, self.view(current)[0]["blockers"], "a stale marker blocks nothing")

    def test_s3_replace_again_over_stale_markers(self):
        _, current, _, markers = self.crash_after_replacement()
        payload = self.replacement(current)
        self.assertEqual({path: self.marker_bytes(path) for path in markers}, markers,
                         "read-only prepare writes nothing")
        third = self.claim_replacement(current, "replace-again", payload)
        self.assert_replaced(current, third, git_status="rejected")
        self.assertEqual([path.name for path in markers if path.exists()], [],
                         "the locked writer removes the stale markers")

    def test_s3_replace_crash_then_cancel_keeps_markers(self):
        started, current, _, markers = self.crash_after_replacement()
        response = self.submit(current, "cancel-crashed", "cancel",
                               self.cancel_payload(self.decision(current, "cancel this workflow")))
        state = json.loads((current["root"] / current["state_ref"]).read_text(encoding="utf-8"))
        self.assertEqual(state["current_state"], "CANCELLED")
        parent = started["lifecycle_event"]["id"]
        listed = {(child["attempt_id"], child["child_id"])
                  for child in response["result"]["unterminated_children"]}
        self.assertLessEqual({(started["attempt_id"], parent), (started["attempt_id"], parent + ".worker")},
                             listed, "the old child and its delegated writer may still run")
        self.assertEqual({path: self.marker_bytes(path) for path in markers}, markers,
                         "cancel keeps the retained markers")

    @staticmethod
    def marker_bytes(path):
        return SessionlessAttemptLifecycleTests._path_bytes(path)

    def test_s5_replace_over_limit_warns_and_stays_replayable(self):
        over = ["Attempt 6 exceeds slot_attempts=5."]
        held = self.claim_armed(self.base())
        self.assertNotIn("warnings", held["result"])
        for number in range(2, 6):  # slot_attempts is 5
            held = self.claim_replacement(held, f"replace-{number}", self.replacement(held))
            self.assertNotIn("warnings", held["result"])
        self.assertEqual(held["boundary"]["attempt"], 5)
        self.assertNotIn("warnings", self.view(held)[0])
        payload = self.replacement(held)
        publications = len(self.knowledge(held)["publications"])
        held = self.claim_replacement(held, "replace-6", payload)
        self.assertEqual(held["boundary"]["attempt"], 6)
        self.assertEqual(held["result"].get("warnings"), over)
        self.assertEqual(len(self.knowledge(held)["publications"]), publications + 1)

        state_path, workflow = held["root"] / held["state_ref"], held["workflow"]
        before = state_path.read_bytes()
        operation_id = f"{workflow}:p2-replace-6"
        self.assertEqual(self.view(held)[0].get("warnings"), over)
        recorded = held["operations"].operation(held["root"], operation_id, host=held["host"])
        self.assertEqual(recorded["result"], held["result"])
        replayed = _host_request(held["root"], "submit", {
            "workflow_id": workflow, "expected_revision": held["revisions"]["replace-6"],
            "operation_id": operation_id, "action": "claim", "payload": payload})
        self.assertEqual(replayed["result"]["result"], held["result"])
        self.assertIsNone(replayed.get("reservation"), "a replay grants no launch")
        self.assertEqual(state_path.read_bytes(), before, "reading back writes nothing")

        held = self.finish_attempt(self.start_attempt(held), change=False, integrate=False, content=b"")
        self.non_deliver(held, "non-delivery-over")
        self.assert_not_delivered(held)
        self.submit(held, "cancel", "cancel",
                    self.cancel_payload(self.decision(held, "cancel this workflow")))
        state = json.loads((held["root"] / held["state_ref"]).read_text(encoding="utf-8"))
        self.assertEqual(state["current_state"], "CANCELLED")

    def veto(self, ctx, reservation=None):
        return host_callback(ctx["root"], ctx["workflow"], ctx["attempt_id"], {
            "tool_call_id": "s3-veto", "index": 0, "role": ctx["boundary"]["role"], "status": "vetoed",
            "reason": "fixture admission veto"}, reservation=reservation or ctx["reservation"])

    def assert_veto_closed(self, ctx):
        knowledge = self.knowledge(ctx)
        self.assertEqual([knowledge.get(key) for key in ("outstanding_boundary", "dispatch_claim")], [None, None])
        resolution = self.resolution(ctx, ctx["boundary"]["dispatch_id"])
        self.assertEqual(
            {key: resolution[key] for key in ("outcome", "return", "acceptance", "receipt")},
            {"outcome": "not_started", "return": None, "acceptance": None, "receipt": None})
        view, entry = self.view(ctx)
        self.assertEqual((entry["status"], entry["outstanding"]), ("rejected", False))
        self.assertEqual(view["outstanding_attempt_ids"], [])

    def assert_uncharged_retry(self, ctx):
        self.submit(ctx, "after-veto", "arm", self.arm_request(ctx, list(ctx["boundary"]["allowed_paths"])))
        again = self.claim_armed(ctx)
        self.assertEqual(again["boundary"]["attempt"], ctx["boundary"]["attempt"],
                         "a vetoed attempt is not charged")

    def test_s3_veto_closes_itself(self):
        with self.subTest("the veto callback closes the attempt in its own CAS"):
            ctx = self.claim_armed(self.base())
            root, state_ref = ctx["root"], ctx["state_ref"]
            head = ctx["git"](root, "rev-parse", "HEAD")
            before = (root / state_ref).read_bytes()
            with self.assertRaises(CheckError):
                self.veto(ctx, reservation="0" * 64)
            self.assertEqual((root / state_ref).read_bytes(), before, "a foreign reservation cannot veto")
            sequence = self.knowledge(ctx)["publication_seq"]
            self.veto(ctx)
            self.assertEqual(self.knowledge(ctx)["publication_seq"], sequence + 1, "one CAS")
            self.assert_veto_closed(ctx)
            self.assertEqual(ctx["git"](root, "rev-parse", "HEAD"), head)
            self.assert_uncharged_retry(ctx)

        for closer in ("non-delivery", "replacement"):
            with self.subTest("host died between the veto file and the CAS", closer=closer):
                ctx = self.claim_armed(self.base())
                with patch.object(ctx["operations"], "_commit", side_effect=RuntimeError("host died")), \
                        self.assertRaisesRegex(RuntimeError, "host died"):
                    self.veto(ctx)
                self.assertTrue((ctx["root"] / lifecycle.lifecycle_ref(
                    ctx["workflow"], ctx["payload"]["boundary"], "vetoed")).is_file(), "fixture precondition")
                self.assertEqual(self.knowledge(ctx)["dispatch_claim"], ctx["payload"]["claim"])
                if closer == "non-delivery":
                    self.assertEqual(self.non_deliver(ctx)["result"]["outcome"], "not_started")
                    self.assert_veto_closed(ctx)
                    self.assert_uncharged_retry(ctx)
                else:
                    new = self.claim_replacement(ctx, "replace-vetoed", self.replacement(ctx))
                    self.assertEqual(self.resolution(ctx, ctx["boundary"]["dispatch_id"])["outcome"],
                                     "not_started")
                    self.assertEqual(new["boundary"]["attempt"], ctx["boundary"]["attempt"],
                                     "a vetoed attempt is not charged")

    def rearm_request(self, ctx, paths, **binding):
        try:
            return self.arm_request(ctx, paths, **binding)
        except CheckError as error:
            self.fail(f"re-arm behavior missing: core-prepare refused with {error.code}: {error}")

    def refused_rearm(self, ctx, name, paths, **binding):
        """A re-arm refused by prepare or submit keeps the armed boundary."""
        held = self.knowledge(ctx)["outstanding_boundary"]
        with self.assertRaises(CheckError):
            request = self.arm_request(ctx, paths, **binding)
            revision = ctx["operations"].inspect(ctx["root"], ctx["workflow"], host=ctx["host"])["revision"]
            host_submit(ctx["root"], ctx["workflow"], revision, f"{ctx['workflow']}:p2-{name}",
                        "arm", request, host=ctx["host"])
        self.assertEqual(self.knowledge(ctx)["outstanding_boundary"], held, name)

    def rearm_and_claim(self, ctx, paths, **binding):
        """Re-arm the unclaimed work and claim it; only the claim creates and charges an attempt."""
        def attempts():
            return len(ctx["operations"].inspect(ctx["root"], ctx["workflow"], host=ctx["host"])["attempts"])

        charged, count = self.active_boundary(ctx)["attempt"], attempts()
        request = self.rearm_request(ctx, paths, **binding)
        with self.assertRaises(ctx["operations"].OperationError) as stale:
            host_submit(ctx["root"], ctx["workflow"], "0" * 64, f"{ctx['workflow']}:p2-rearm-stale",
                        "arm", request, host=ctx["host"])
        self.assertEqual(stale.exception.code, "stale_revision")
        self.submit(ctx, "rearm", "arm", request)
        self.assertEqual(self.knowledge(ctx)["outstanding_boundary"], request["boundary"])
        self.assertEqual(attempts(), count, "arming creates no attempt")
        claimed = self.claim_armed(ctx)
        self.assertEqual(claimed["boundary"]["attempt"], charged, "the replaced arm is not charged")
        self.assertEqual(attempts(), count + 1)

    def test_s3_rearm_unclaimed_same_work(self):
        from test_runtime_state_publication import claim_payload_for_state

        with self.subTest("baseline drift"):
            ctx = self.base()
            payload, boundary = claim_payload_for_state(ctx["root"], ctx["workflow"], ctx["state_ref"])
            ctx = {**ctx, "payload": payload, "boundary": boundary}
            paths = list(boundary["allowed_paths"])
            target = ctx["root"] / paths[0]
            original = target.read_bytes() if target.is_file() else None
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes((original or b"") + b"# s3 baseline drift\n")
            self.refused(ctx, "claim-drifted", "claim", payload, recorded=True)
            if original is None:
                target.unlink()
            else:
                target.write_bytes(original)
            self.refused_rearm(ctx, "other-work", [])
            self.rearm_and_claim(ctx, paths)

        with self.subTest("remediation keeps its exact debt binding"):
            ctx = self.debted()
            paths, refs = [ctx["changed_path"]], [self.receipt(ctx)["receipt_id"]]
            self.submit(ctx, "remediation", "arm", self.arm_request(ctx, paths, debt_refs=refs))
            self.refused_rearm(ctx, "other-debt", paths, debt_refs=refs + ["f" * 64])
            self.refused_rearm(ctx, "debt-dropped", paths)
            self.rearm_and_claim(ctx, paths, debt_refs=refs)

    def test_s3_non_delivery_without_terminal(self):
        from test_runtime_state_publication import drive_omp_hook
        held = self.claim_armed(self.base())
        paths = list(held["boundary"]["allowed_paths"])
        for number in range(2, 6):  # slot_attempts is 5
            held = self.claim_replacement(held, f"replace-{number}", self.replacement(held))
            self.assertNotIn("warnings", held["result"])
        self.assertEqual(held["boundary"]["attempt"], 5)
        held = self.start_attempt(held)
        root, workflow = held["root"], held["workflow"]
        delta = Path(held["workspace"]) / held["changed_path"]
        delta.parent.mkdir(parents=True, exist_ok=True)
        delta.write_bytes(b"s3 silent child delta\n")

        def git_state():
            return (held["git"](root, "rev-parse", "HEAD"), held["git"](root, "ls-files", "-s"),
                    SessionlessAttemptLifecycleTests._path_bytes(root / held["changed_path"]))

        git = git_state()
        self.assertIn("non-delivery", self.view(held)[0]["allowed_actions"])
        response = self.non_deliver(held)
        self.assertEqual(response["result"]["outcome"], "not_delivered")
        self.assert_not_delivered(held)
        self.assertIsNone(self.knowledge(held).get("dispatch_claim"))
        self.assertEqual(self.view(held)[0]["outstanding_attempt_ids"], [])
        evidence = root / f".agents/orchestration/runtime/{workflow}-evidence"
        self.assertFalse((evidence / "core-parent-live.json").exists())
        self.assertEqual(git_state(), git, "non-delivery leaves Git untouched")

        def written():
            return ((root / held["state_ref"]).read_bytes(),
                    {path.name: path.read_bytes() for path in evidence.rglob("*") if path.is_file()},
                    held["git"](root, "for-each-ref"))

        before = written()
        event = held["lifecycle_event"]
        self.assertEqual(host_callback(root, workflow, held["attempt_id"], {
            "tool_call_id": event["parentToolCallId"], "index": 0, "role": held["boundary"]["role"],
            "status": "completed", "child_id": event["id"], "session_file": event["sessionFile"]}),
            {"late": True})
        native = drive_omp_hook(root, held["main_session"], lifecycle={**event, "status": "completed"})
        self.assertTrue(native["handled"], native)
        self.assertEqual(written(), before, "late callbacks write nothing")

        over = ["Attempt 6 exceeds slot_attempts=5."]
        self.assertNotIn("warnings", self.view(held)[0])
        armed = self.submit(held, "rearm-over", "arm", self.arm_request(held, paths))
        self.assertEqual(armed["result"].get("warnings"), over)
        self.assertEqual(self.view(held)[0].get("warnings"), over, "inspect warns before the claim")
        sixth = self.claim_armed(held)
        self.assertEqual(sixth["boundary"]["attempt"], 6)
        self.assertEqual(sixth["result"].get("warnings"), over)
        self.assertEqual(self.view(sixth)[0].get("warnings"), over)
        self.non_deliver(sixth, "non-delivery-over")
        self.assertNotIn("warnings", self.view(sixth)[0])
        self.assert_not_delivered(sixth)

    def publish_testing(self, ctx, delivery_return):
        from knowledge_transition import build_decision
        from test_runtime_state_publication import pointer_file
        root = ctx["root"]
        state = json.loads((root / ctx["state_ref"]).read_text(encoding="utf-8"))
        decision = pointer_file(
            root, f".agents/orchestration/runtime/{ctx['workflow']}-evidence/s3-ready.json",
            build_decision(root, state, "implementation_ready", "TESTING",
                           {"rationale": "fixture replacement delivered", "evidence": [delivery_return]}))
        self.submit(ctx, "ready", "transition-publish",
                    {"event": "implementation_ready", "target": "TESTING", "decision": decision})
        state = json.loads((root / ctx["state_ref"]).read_text(encoding="utf-8"))
        self.assertEqual(state["current_state"], "TESTING")

    # --- Pinned Phase 2 B command surface (design 4.2-5.3, plan CHG-007..010). Adjust names here only. ---
    def decision(self, ctx, text):
        """user_decision_ref: an immutable put-evidence pointer quoting the user's decision."""
        return _host_request(ctx["root"], "put-evidence", {
            "workflow_id": ctx["workflow"], "name_hint": "p2-user-decision.md",
            "content_text": f"User decision: {text}\n"})["result"]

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

    def refused(self, ctx, name, action, payload, *, recorded=False):
        """The host must refuse with no state effect; an unsupported action is Phase 2 missing, not a refusal.
        `recorded`: the host stores this refusal as an operation (claim, finalize-return)."""
        operations, root, workflow, state_ref = (ctx[key] for key in
                                                 ("operations", "root", "workflow", "state_ref"))

        def effects():
            if not recorded:
                return (root / state_ref).read_bytes()
            state = json.loads((root / state_ref).read_text(encoding="utf-8"))
            knowledge = state["execution"]["project_knowledge"]
            return ({key: knowledge.get(key) for key in (
                        "dispatch_claim", "outstanding_boundary", "attempts", "boundary_history", "publications")},
                    state["metadata"]["raw_context"].get("agent_outputs"), state["execution"].get("review_cycle"),
                    ctx["git"](root, "rev-parse", "HEAD"))

        before = effects()
        view = operations.inspect(root, workflow, host=ctx["host"])
        with self.assertRaises(operations.OperationError) as caught:
            host_submit(root, workflow, view["revision"], f"{workflow}:p2-{name}", action,
                        payload, host=ctx["host"])
        if "supported action" in str(caught.exception):
            self.fail(f"Phase 2 behavior missing: {action!r} is not a host action: {caught.exception}")
        self.assertEqual(effects(), before, f"{name}: refusal must not mutate state")
        return caught.exception

    def non_deliver(self, ctx, name="non-delivery"):
        return self.submit(ctx, name, "non-delivery",
                           {"attempt_id": ctx["attempt_id"], "reason_ref": self.reason(ctx)})

    def active_boundary(self, ctx):
        active = self.knowledge(ctx).get("outstanding_boundary")
        self.assertIsNotNone(active, "an admitted attempt must leave an outstanding boundary")
        return json.loads((ctx["root"] / active["ref"]).read_text(encoding="utf-8"))

    def arm_request(self, ctx, paths, *, debt_refs=None):
        import uuid
        from test_runtime_state_publication import pointer_file
        root, workflow, state_ref = ctx["root"], ctx["workflow"], ctx["state_ref"]
        state = json.loads((root / state_ref).read_text(encoding="utf-8"))
        value = copy.deepcopy(json.loads((root / ctx["boundary"]["dispatch"]["ref"]).read_text(encoding="utf-8")))
        value["dispatch_id"] = f"p2-arm-{uuid.uuid4().hex[:10]}"
        prefix = f".agents/orchestration/runtime/{workflow}-evidence/"
        dispatch = pointer_file(root, prefix + f"p2-dispatch-{uuid.uuid4().hex}.json", value)
        # A missing-knowledge debt scope is narrower than the repair, so prepare itself needs the receipts.
        debt = {"debt_refs": debt_refs} if self.PREPARE_DEBT else {}
        prepared = core.prepare(root, state, {"dispatch": dispatch, "allowed_paths": paths, **debt})
        baseline = pointer_file(root, prefix + f"p2-baseline-{uuid.uuid4().hex}.json", prepared["baseline"])
        preflight = pointer_file(root, prefix + f"p2-preflight-{uuid.uuid4().hex}.json", prepared["preflight"])
        boundary = pointer_file(root, prefix + f"p2-boundary-{uuid.uuid4().hex}.json",
                                {**prepared["boundary"], "baseline": baseline, "preflight": preflight})
        request = {"dispatch": dispatch, "allowed_paths": paths, "boundary": boundary,
                   "baseline": baseline, "preflight": preflight}
        if debt_refs is not None:
            request["debt_refs"] = debt_refs
        return request

    def copy_tree(self, source):
        import shutil
        from test_knowledge_candidate_integration import remove_git_dir
        root = Path(tempfile.mkdtemp(prefix="p2-copy-")).resolve()
        self.addCleanup(remove_git_dir, root)
        shutil.copytree(source, root, dirs_exist_ok=True)
        return root

    def test_s6_cr004_disabled_policy_captures_no_registry(self):
        """CR-004 control: without knowledge there are no registry bytes to compare."""
        ctx = self.fixture(change=True, integrate=True, capture="armed_implementation")
        self.accept_delivery(ctx)
        receipt = core.pointer(ctx["root"], ctx["workflow"],
                               self.resolution(ctx, ctx["boundary"]["dispatch_id"])["receipt"])
        self.assertIs(receipt["enabled"], False)
        self.assertNotIn("actual_registry", receipt)

    def debted(self, **drive_options):
        """Integrated implementer attempt finalized with a genuine failed return: one open integrated_debt."""
        ctx = self.fixture(change=True, integrate=True, capture="armed_implementation", **drive_options)
        self.fail_delivery(ctx)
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
        self.assert_not_delivered(ctx)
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

    def test_p2_v006_non_delivery_of_integrated_attempt_keeps_effect_without_debt_or_progress_block(self):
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
        self.assert_not_delivered(ctx)
        self.assertEqual(view["outstanding_attempt_ids"], [])
        self.assertEqual(self.debt_blockers(view), [], "a missing return is not debt")
        for allowed in ("transition-publish", "arm"):
            self.assertIn(allowed, view["allowed_actions"])
        self.assertEqual(self.replay(ctx, "non-delivery", "non-delivery", payload), response)

    def test_p2_v006_pending_integrated_attempt_is_not_debt_and_stays_finalizable(self):
        ctx = self.fixture(change=True, integrate=True)
        view, entry = self.view(ctx)
        self.assertEqual(entry["status"], "integrated")
        self.assertEqual(self.debt_blockers(view), [], "integrated plus pending is waiting, not debt")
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
        view, entry = self.view(ctx)
        self.assertEqual(entry["receipt"], receipt, "settlement facts must not rewrite the receipt")
        self.assertEqual(self.debt_blockers(view), [])

    def test_p2_v006_non_delivery_then_replacement_pre_is_admitted_with_original_role_phase_and_scope(self):
        ctx = self.fixture(change=True, integrate=True)
        head = ctx["git"](ctx["root"], "rev-parse", "HEAD")
        self.non_deliver(ctx)
        self.assert_not_delivered(ctx)
        self.assertEqual(self.debt_blockers(self.view(ctx)[0]), [])
        paths = list(ctx["boundary"]["allowed_paths"])
        response = self.submit(ctx, "replacement", "arm", self.arm_request(ctx, paths))
        self.assertEqual(ctx["git"](ctx["root"], "rev-parse", "HEAD"), head)
        self.assertEqual(response["status"], "committed")
        boundary = self.active_boundary(ctx)
        self.assertEqual(boundary["role"], ctx["boundary"]["role"])
        self.assertEqual(boundary["state"], ctx["boundary"]["state"])
        self.assertEqual(boundary["allowed_paths"], paths)
        view = ctx["operations"].inspect(ctx["root"], ctx["workflow"], host=ctx["host"])
        self.assertEqual(len(view["outstanding_attempt_ids"]), 1, "exactly one replacement is open")
        self.assertNotIn(ctx["attempt_id"], view["outstanding_attempt_ids"])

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
        self.assertEqual(ctx["git"](root, "rev-parse", "HEAD"), head)
        self.assertEqual(self.replay(ctx, "cancel", "cancel", payload), response)

    def test_p2_v006_successor_and_cancel_refuse_forged_user_decisions(self):
        ctx = self.debted()
        receipt = self.receipt(ctx)
        forged = (True, "approved", {"ref": ".agents/orchestration/runtime/missing.json",
                                     "sha256": "0" * 64})
        for index, decision in enumerate(forged):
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
        self.assertEqual(entry["delivery"], "failed", "acceptance is not a delivery")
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
        request = self.return_request(ctx)
        response = self.submit(ctx, "commit-delivery", "finalize-return", request)
        self.assertEqual(response["status"], "committed")
        return request, response

    def fail_delivery(self, ctx):
        """A genuine failed return (compile failed) finalized after integration: the real source of debt."""
        response = self.submit(ctx, f"fail-delivery-{ctx['round']}", "finalize-return",
                               self.return_request(ctx, success=False))
        self.assertEqual(response["status"], "committed")
        self.assertIs(response["result"]["ordinary_success"], False)

    def return_request(self, ctx, *, success=True, delta=True, **changes):
        """Stored implementer return and evidence for the outstanding boundary; `changes` corrupt the return."""
        import uuid
        from test_check_result_contract import GATE, build_evidence, build_result
        from test_runtime_state_publication import pointer_file
        root, workflow, state_ref = ctx["root"], ctx["workflow"], ctx["state_ref"]
        dispatch_value = json.loads((root / ctx["boundary"]["dispatch"]["ref"]).read_text(encoding="utf-8"))
        dispatch_id, changed_path = dispatch_value["dispatch_id"], ctx["changed_path"]
        written = ctx.get("changed_paths", [changed_path]) if delta else []
        prefix = f".agents/orchestration/runtime/{workflow}-evidence/"
        variant = dispatch_value.get("variant", "implementer.change")
        phase = ctx["boundary"]["state"]
        ready = "remediation_ready" if phase == "REMEDIATION" else "implementation_ready"
        payload = build_result(
            root, workflow_id=workflow, dispatch_id=dispatch_id, agent="implementer",
            executor_agent="implementer", current_state=phase, variant=variant,
            proposed_event=ready if success else "compile_failed",
            changed_paths=written)
        payload["context_preflight"]["role_instruction"] = ".agents/agent_instructions/implementer.md"
        config = dispatch_value.get("agent_config") or {}
        if config:
            payload["context_preflight"].update(
                runtime=config.get("runtime", payload["context_preflight"]["runtime"]),
                resolved_model=config.get("model", payload["context_preflight"]["resolved_model"]),
                repository_root=config.get("repository_root", payload["context_preflight"]["repository_root"]))
        payload["result"]["compile_validation"]["result"] = "passed" if success else "failed"
        payload["result"]["impact_handoff"]["changed_files"] = written
        payload.update(changes)
        delivery_return = pointer_file(root, prefix + f"p2-delivery-return-{uuid.uuid4().hex}.json", payload)
        ordinary = pointer_file(root, prefix + f"p2-delivery-ordinary-{uuid.uuid4().hex}.json", build_evidence(
            dispatch_id=dispatch_id, method="baseline_comparison", mutation_observed=False,
            baseline_ref=ctx["boundary"]["baseline"]["ref"], actual_changed_paths=written,
            gate_paths_read=[GATE]))
        state = json.loads((root / state_ref).read_text(encoding="utf-8"))
        return {"boundary": state["execution"]["project_knowledge"]["outstanding_boundary"],
                "return": delivery_return, "ordinary_evidence": ordinary}

    def test_p2_v007_invalidating_an_ordinarily_accepted_delivery_reopens_debt_and_blocks_progress(self):
        # CR-002: debt must follow the effective receipt settlement, not the retirement stamp that
        # only a non-delivery writes; an ordinarily accepted delivery never carries that stamp.
        ctx = self.fixture(change=True, integrate=True, capture="armed_implementation")
        root = ctx["root"]
        request, committed = self.accept_delivery(ctx)
        # A lost reply is settled by the operation record only.
        state_bytes = (root / ctx["state_ref"]).read_bytes()
        self.assertEqual(self.replay(ctx, "commit-delivery", "finalize-return", request), committed)
        self.assertEqual((root / ctx["state_ref"]).read_bytes(), state_bytes, "same-ID replay writes nothing")
        def accepted_fields():
            state = json.loads((root / ctx["state_ref"]).read_text(encoding="utf-8"))
            return (state["execution"]["project_knowledge"]["boundary_history"],
                    state["metadata"]["raw_context"]["agent_outputs"], state["execution"]["review_cycle"])
        accepted = accepted_fields()
        with self.assertRaisesRegex(ctx["operations"].OperationError, "exact outstanding boundary"):
            host_submit(root, ctx["workflow"], self.view(ctx)[0]["revision"],
                        f"{ctx['workflow']}:p2-commit-delivery-again", "finalize-return", request, host=ctx["host"])
        self.assertEqual(accepted_fields(), accepted, "a new-ID repeat must not accept or advance anything")
        view, entry = self.view(ctx)
        receipt = entry["receipt"]
        self.assertEqual(entry["delivery"], "accepted", "the ordinary commit must accept the delivery")
        self.assertEqual(entry["settlement"]["kind"], "delivered")
        self.assertEqual(entry["settlement"]["receipt_ref"], receipt["receipt_id"])
        self.assertEqual(self.debt_blockers(view), [], "an effective delivered settlement leaves no debt")
        self.assertNotIn("remediation_hint", view, "a settled receipt needs no remediation advice")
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
        self.assertEqual(view.get("remediation_hint"),
                         {"action": "arm", "debt_refs": [receipt["receipt_id"]]})
        self.assertEqual(ctx["git"](root, "rev-parse", "HEAD"), head, "invalidate runs no Git")
        self.assertEqual((root / ctx["changed_path"]).read_bytes(), b"p2 integrated pre tester bytes\n")
        marker = self.decision(ctx, "forward-progress probe")
        for name, action, payload in (
                ("progress-complete", "complete", {"completion": marker}),
                ("progress-transition", "transition-publish",
                 {"event": "implementation_ready", "target": "TESTING", "decision": marker})):
            refusal = self.refused(ctx, name, action, payload)
            self.assertIn("integrated_debt", f"{getattr(refusal, 'code', '')} {refusal}", name)

    def test_p2_v007_debt_arm_takes_only_well_formed_debt_refs_and_no_consent(self):
        from knowledge_request_validation import build_request, validate_request
        ctx = self.debted()
        receipt = self.receipt(ctx)["receipt_id"]
        paths = [ctx["changed_path"]]
        attempts = len(self.view(ctx)[0]["attempts"])
        request = self.arm_request(ctx, paths, debt_refs=[receipt])
        state = json.loads((ctx["root"] / ctx["state_ref"]).read_text(encoding="utf-8"))
        prepare = {"dispatch": request["dispatch"], "allowed_paths": paths, "debt_refs": [receipt]}
        core.prepare(ctx["root"], state, prepare)  # control: the debt refs alone prepare
        validate_request("core-prepare", prepare)
        with self.subTest(surface="arm without consent"):
            validate_request("arm", request)
        malformed = ([], [""], [receipt, receipt], receipt)
        for index, refs in enumerate((*malformed, ["f" * 64])):
            self.refused(ctx, f"debt-refs-{index}", "arm", {**request, "debt_refs": refs})
        self.refused(ctx, "ordinary-arm-over-debt", "arm", self.arm_request(ctx, paths))
        for index, refs in enumerate(malformed):
            with self.subTest(surface="core-prepare", debt_refs=index), self.assertRaises(CheckError):
                validate_request("core-prepare", {**prepare, "debt_refs": refs})

        # A user decision is no longer part of a debt arm: supplying one is refused, not ignored.
        decision = self.decision(ctx, f"approve remediation of {receipt}")
        for value in (None, True):
            self.refused(ctx, f"debt-consent-{value}", "arm", {**request, "consent": value})
        consented = {**prepare, "consent": decision}
        with self.subTest(consent="direct core-prepare"), self.assertRaises(CheckError):
            core.prepare(ctx["root"], state, consented)
        with self.subTest(consent="preflight"), self.assertRaises(CheckError):
            validate_request("core-prepare", consented)
        with self.subTest(consent="request builder"), self.assertRaises(CheckError):
            build_request(ctx["root"], state, "core-prepare", {"fields": consented})
        with self.subTest(consent="host arm"):
            self.refused(ctx, "debt-consent-decision", "arm", {**request, "consent": decision})
            view = self.view(ctx)[0]
            self.assertEqual(len(self.debt_blockers(view)), 1)
            self.assertEqual(len(view["attempts"]), attempts, "refusals must not charge an attempt")

    def test_p2_v007_remediation_admits_only_original_role_phase_and_exact_receipt_path_union(self):
        ctx = self.debted()
        receipt = self.receipt(ctx)
        paths = [ctx["changed_path"]]
        refs = [receipt["receipt_id"]]
        beyond = next((path for path in ctx["boundary"]["allowed_paths"] if path != ctx["changed_path"]),
                      "p2_outside_receipt_scope/test_extra.py")
        before = (ctx["root"] / ctx["state_ref"]).read_bytes()
        with self.assertRaises(CheckError):
            wide = self.arm_request(ctx, paths + [beyond], debt_refs=refs)
            host_submit(ctx["root"], ctx["workflow"], self.view(ctx)[0]["revision"],
                        f"{ctx['workflow']}:p2-remediation-wide", "arm", wide, host=ctx["host"])
        self.assertEqual((ctx["root"] / ctx["state_ref"]).read_bytes(), before,
                         "scope wider than the receipt paths must not be admitted")
        request = self.arm_request(ctx, paths, debt_refs=refs)
        response = self.submit(ctx, "remediation", "arm", request)
        self.assertEqual(response["status"], "committed")
        # A lost reply is answered from the operation record; the same ID never carries another request.
        armed = (ctx["root"] / ctx["state_ref"]).read_bytes()
        self.assertEqual(self.replay(ctx, "remediation", "arm", request), response)
        with self.assertRaises(ctx["operations"].OperationError):
            self.replay(ctx, "remediation", "arm", self.arm_request(ctx, paths, debt_refs=refs))
        self.assertEqual((ctx["root"] / ctx["state_ref"]).read_bytes(), armed)
        self.assertNotIn("consent", {fact["kind"] for group in self.knowledge(ctx)["publications"]
                                     for fact in group["facts"]})
        boundary = self.active_boundary(ctx)
        self.assertEqual(boundary["role"], ctx["boundary"]["role"], "remediation keeps the receipt role")
        self.assertEqual(boundary["state"], ctx["boundary"]["state"], "remediation keeps the original phase")
        self.assertEqual(sorted(boundary["allowed_paths"]), sorted(paths),
                         "authority scope is exactly the receipt path union, not the whole unit")
        view = self.view(ctx)[0]
        self.assertEqual(len(view["outstanding_attempt_ids"]), 1)
        self.assertEqual(len(self.debt_blockers(view)), 1, "admission alone settles nothing")
        self.assertNotIn("remediation_hint", view, "an armed, unclaimed remediation needs no advice")
        rearm = self.arm_request(ctx, paths, debt_refs=refs)
        self.assertEqual(self.submit(ctx, "remediation-rearm", "arm", rearm)["status"], "committed")
        self.assertEqual(self.knowledge(ctx)["outstanding_boundary"], rearm["boundary"])
        self.assertIsNone(self.knowledge(ctx).get("dispatch_claim"))
        rearmed = self.active_boundary(ctx)
        self.assertNotEqual(rearmed["attempt_id"], boundary["attempt_id"])
        self.assertEqual(rearmed["attempt"], boundary["attempt"], "the replaced arm is not charged")
        self.assertEqual(self.view(ctx)[0]["outstanding_attempt_ids"], [rearmed["attempt_id"]])
        concurrent = self.arm_request(ctx, paths, debt_refs=refs)
        self.claim_armed(ctx)
        self.assertNotIn("remediation_hint", self.view(ctx)[0], "a claimed remediation needs no advice")
        self.assertEqual(self.refused(ctx, "second-open-remediation", "arm", concurrent).code, "slot_busy")

    def test_p2_v007_second_failed_remediation_accumulates_debt_and_binds_every_receipt(self):
        ctx = self.debted()
        first = self.receipt(ctx)
        paths = [ctx["changed_path"]]
        self.submit(ctx, "remediation-1", "arm", self.arm_request(ctx, paths, debt_refs=[first["receipt_id"]]))
        second_ctx = self.drive(ctx, change=True, integrate=True, content=b"p2 failed remediation bytes\n")
        self.fail_delivery(second_ctx)
        second = self.receipt(second_ctx)
        self.assertNotEqual(second["receipt_id"], first["receipt_id"])
        view = self.view(second_ctx)[0]
        self.assertEqual(len(self.debt_blockers(view)), 2, "the failed remediation joins the lineage")
        self.assertEqual(self.receipt(ctx)["receipt_id"], first["receipt_id"], "first receipt stays open")
        self.assertNotIn("arm", view["allowed_actions"])
        refs = [first["receipt_id"], second["receipt_id"]]
        ordered = [item["receipt_ref"] for item in view["debt"]]
        self.assertCountEqual(ordered, refs)
        self.assertEqual(view.get("remediation_hint"), {"action": "arm", "debt_refs": ordered})
        for index, ref in enumerate(refs):
            self.refused(second_ctx, f"partial-debt-{index}", "arm",
                         self.arm_request(second_ctx, paths, debt_refs=[ref]))
        response = self.submit(second_ctx, "remediation-2", "arm",
                               self.arm_request(second_ctx, paths, debt_refs=refs))
        self.assertEqual(response["status"], "committed")
        self.assertEqual(sorted(self.active_boundary(second_ctx)["allowed_paths"]), sorted(paths))

    def test_p2_v007_receipt_from_another_lineage_is_never_admitted_or_skipped(self):
        ctx = self.debted()
        # A receipt ID digests its content: identical fixtures frozen in the same second share one.
        other = self.debted(content=b"p2 foreign lineage bytes\n")
        own, foreign = self.receipt(ctx), self.receipt(other)
        self.assertNotEqual(own["receipt_id"], foreign["receipt_id"], "the foreign receipt must be foreign")
        paths = [ctx["changed_path"]]
        for index, refs in enumerate(([own["receipt_id"], foreign["receipt_id"]], [foreign["receipt_id"]])):
            self.refused(ctx, f"cross-lineage-{index}", "arm", self.arm_request(ctx, paths, debt_refs=refs))
        view = self.view(ctx)[0]
        self.assertEqual(len(self.debt_blockers(view)), 1)
        self.assertEqual(view["outstanding_attempt_ids"], [])

    # --- A4: a TESTING tester's integrated edit whose report leaves only production failures. ---
    def open_testing(self, ctx, debt_refs=None):
        """Open the real tester stage, then arm and claim one TESTING dispatch."""
        from test_check_result_contract import build_dispatch
        from test_knowledge_candidate_integration import run_tester_stage
        from test_runtime_state_publication import pointer_file
        root, workflow = ctx["root"], ctx["workflow"]
        state = json.loads((root / ctx["state_ref"]).read_text(encoding="utf-8"))
        code, out, err = run_tester_stage(["open", "--root", str(root), "--workflow-id", workflow,
                                           "--case-id", "VP-001", "--requirement-id", "REQ-001",
                                           "--testing-source-state", state["testing"]["source_state"],
                                           "--report", state["artifacts"]["implementation_report"]])
        self.assertEqual(code, 0, out + err)
        dispatch = build_dispatch(
            workflow_id=workflow, dispatch_id="a4-template", current_state="TESTING", agent="tester",
            variant="tester.verify", allowed_events=["tests_passed", "production_failure", "testing_blocked"],
            mutation_boundary={"ownership": "test_only", "write_intent": "test_artifacts",
                               "baseline_required": True})
        dispatch["agent_config"]["repository_root"] = str(root)
        template = pointer_file(root, f".agents/orchestration/runtime/{workflow}-evidence/a4-template.json", dispatch)
        request = self.arm_request({**ctx, "boundary": {"dispatch": template}}, ["tests/test_refund.py"],
                                   debt_refs=debt_refs)
        ctx["round"] += 1
        self.submit(ctx, f"a4-arm-{ctx['round']}", "arm", request)
        return self.claim_armed(ctx)

    def testing_base(self):
        """A TESTING workspace before its stage opens, selecting two cases."""
        ctx = self.base("pre_open_testing")
        state = json.loads((ctx["root"] / ctx["state_ref"]).read_text(encoding="utf-8"))
        plan_path = ctx["root"] / state["artifacts"]["test_execution_plan"]
        plan = json.loads(plan_path.read_bytes())
        plan["selected_cases"]["direct"] = ["VP-001", "VP-002"]
        plan_path.write_bytes(canonical_bytes(plan))
        return ctx

    def deliver_testing(self, armed, failures, *, event, delta=True):
        """Run the claimed tester attempt and finalize its sealed `failed` report over exactly `failures`
        ({case_id: classification}); cases absent from it did not run. Returns (ctx, finalize request)."""
        from test_check_result_contract import GATE, build_evidence, build_result
        from test_knowledge_candidate_integration import run_tester_stage
        from test_runtime_state_publication import pointer_file
        started = self.start_attempt(armed)
        root, workflow, state_ref = (started[key] for key in ("root", "workflow", "state_ref"))
        changed = [started["changed_path"]] if delta else []
        ctx = self.finish_attempt(started, change=delta, integrate=delta,
                                  content=f"a4 test edit round {started['round']}\n".encode())
        if not delta:
            self.submit(ctx, f"a4-empty-{ctx['round']}", "reconcile-snapshot", {
                "attempt_id": ctx["attempt_id"], "oid": ctx["snapshot"]["oid"],
                "expected_old_oid": ctx["base_oid"], "decision": "integrate"})
        prefix = f".agents/orchestration/runtime/{workflow}-evidence/"
        state = json.loads((root / state_ref).read_text(encoding="utf-8"))
        token = state["execution"]["dispatch_return"]["cycle_token"]
        artifacts = state["artifacts"]
        plan = json.loads((root / artifacts["test_execution_plan"]).read_bytes())
        report_ref = prefix + "test-report.json"
        pointer_file(root, report_ref, {
            "status": "failed", "cycle_token": token,
            "verification_plan_ref": artifacts["verification_plan"],
            "test_execution_plan_ref": artifacts["test_execution_plan"],
            "source_change_ref": plan["source_change_ref"],
            "testing_source_state": state["testing"]["source_state"],
            "case_results": [{"case_id": case, "result": "failed", "evidence_mode": "executed",
                              "evidence_refs": [artifacts["implementation_report"]]} for case in failures],
            "conclusion": {"result": "failed", "blocking_failures": list(failures)},
            "failures": [{"case_id": case, "classification": value, "probable_cause": "fixture failure"}
                         for case, value in failures.items()]})
        artifacts["test_report"] = report_ref
        self.submit(ctx, f"a4-report-{ctx['round']}", "ordinary-publish", {
            "candidate": pointer_file(root, prefix + f"a4-candidate-{ctx['round']}.json", state)})
        code, out, err = run_tester_stage(["close", "--root", str(root), "--workflow-id", workflow])
        self.assertEqual(code, 0, out + err)

        dispatch = json.loads((root / ctx["boundary"]["dispatch"]["ref"]).read_text(encoding="utf-8"))
        did = dispatch["dispatch_id"]
        payload = build_result(root, workflow_id=workflow, dispatch_id=did, agent="tester",
                               executor_agent="tester", current_state="TESTING", variant="tester.verify",
                               proposed_event=event, changed_paths=changed)
        payload["context_preflight"]["role_instruction"] = ".agents/agent_instructions/tester.md"
        payload["result"] = {"test_report": {"status": "failed", "cycle_token": token, "report_ref": report_ref}}
        state = json.loads((root / state_ref).read_text(encoding="utf-8"))
        request = {"boundary": state["execution"]["project_knowledge"]["outstanding_boundary"],
                   "return": pointer_file(root, prefix + f"a4-return-{did}.json", payload),
                   "ordinary_evidence": pointer_file(root, prefix + f"a4-ordinary-{did}.json", build_evidence(
                       dispatch_id=did, baseline_ref=ctx["boundary"]["baseline"]["ref"],
                       actual_changed_paths=changed, gate_paths_read=[GATE]))}
        response = self.submit(ctx, f"a4-finalize-{ctx['round']}", "finalize-return", request)
        self.assertIs(response["result"]["ordinary_success"], False)
        return ctx, request

    def route_to_implementation(self, ctx, delivery_return):
        from knowledge_transition import build_decision
        from test_runtime_state_publication import pointer_file
        state = json.loads((ctx["root"] / ctx["state_ref"]).read_text(encoding="utf-8"))
        decision = pointer_file(
            ctx["root"], f".agents/orchestration/runtime/{ctx['workflow']}-evidence/a4-production.json",
            build_decision(ctx["root"], state, "production_failure", "IMPLEMENTATION",
                           {"rationale": "only production failures remain", "evidence": [delivery_return]}))
        return {"event": "production_failure", "target": "IMPLEMENTATION", "decision": decision}

    def fork(self, ctx):
        root = self.copy_tree(ctx["root"])
        return {**ctx, "root": root, "host": type(ctx["host"])(root), "revisions": {}}

    def test_a4_first_testing_delivery_with_only_production_failures_leaves_no_debt(self):
        # Partial report: VP-001 still fails, so VP-002 was never run.
        ctx, request = self.deliver_testing(self.open_testing(self.testing_base()),
                                            {"VP-001": "production_code"}, event="production_failure")
        view, entry = self.view(ctx)
        self.assertEqual(self.debt_blockers(view), [], "the delivered test part is settled")
        self.assertEqual(entry["delivery"], "failed", "settling debt is not a passed delivery")
        self.assertEqual(entry["settlement"]["kind"], "delivered")
        self.submit(ctx, "a4-route", "transition-publish", self.route_to_implementation(ctx, request["return"]))
        state = json.loads((ctx["root"] / ctx["state_ref"]).read_text(encoding="utf-8"))
        self.assertEqual(state["current_state"], "IMPLEMENTATION")

    def test_a4_testing_debt_settles_once_only_production_failures_remain_and_withdrawal_reopens_it(self):
        mixed = {"VP-001": "production_code", "VP-002": "test_artifact"}
        ctx, _ = self.deliver_testing(self.open_testing(self.testing_base()), mixed, event="testing_blocked")
        first = self.receipt(ctx)["receipt_id"]
        self.assertEqual(len(self.debt_blockers(self.view(ctx)[0])), 1, "a mixed report leaves the edit indebted")
        marker = self.decision(ctx, "forward-progress probe")
        refusal = self.refused(ctx, "a4-route-over-debt", "transition-publish",
                               {"event": "production_failure", "target": "IMPLEMENTATION", "decision": marker})
        self.assertIn("integrated_debt", f"{refusal.code} {refusal}")

        ctx, _ = self.deliver_testing(self.open_testing(ctx, [first]), mixed, event="testing_blocked")
        second = self.receipt(ctx)["receipt_id"]
        self.assertEqual(len(self.debt_blockers(self.view(ctx)[0])), 2, "a mixed repair joins the debt")

        with self.subTest(delta="empty"):
            done = self.fork(ctx)
            done, request = self.deliver_testing(self.open_testing(done, [first, second]),
                                                 {"VP-001": "production_code"}, event="production_failure",
                                                 delta=False)
            self.assertEqual(self.debt_blockers(self.view(done)[0]), [])
            self.submit(done, "a4-route", "transition-publish",
                        self.route_to_implementation(done, request["return"]))

        ctx, request = self.deliver_testing(self.open_testing(ctx, [first, second]),
                                            {"VP-001": "production_code"}, event="production_failure")
        third = self.receipt(ctx)["receipt_id"]
        view, entry = self.view(ctx)
        self.assertEqual(self.debt_blockers(view), [])
        self.assertEqual((entry["delivery"], entry["settlement"]["kind"]), ("failed", "delivered"))
        self.assertEqual([item["settlement"]["kind"] for item in view["attempts"]
                          if (item.get("receipt") or {}).get("receipt_id") in (first, second)],
                         ["remediated", "remediated"])

        # Withdrawing what settled the debt reopens it; a reverted receipt stays reverted.
        for label, kind, target, reopened in (
                ("invalidate-return", "invalidate", {"kind": "evidence", "ref": request["return"]}, 3),
                ("invalidate-receipt", "invalidate", third, 3),
                ("revert-receipt", "revert", third, 2)):
            with self.subTest(withdrawal=label):
                copied = self.fork(ctx)
                self.submit(copied, "a4-withdraw", "successor", self.successor_payload(
                    kind, target, "withdraw the settling return", self.decision(copied, label)))
                view, entry = self.view(copied)
                self.assertEqual(len(self.debt_blockers(view)), reopened, view["blockers"])
                if kind == "revert":
                    self.assertEqual(entry["settlement"]["kind"], "reverted")

        self.submit(ctx, "a4-route", "transition-publish", self.route_to_implementation(ctx, request["return"]))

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

    def test_p2_v018_successor_and_cancel_reject_missing_consent_with_unchanged_counters(self):
        ctx = self.debted()
        receipt = self.receipt(ctx)
        before = self.p2_counters(ctx)
        self.assertEqual(before["outstanding"], [])
        self.assertEqual(before["delivered"], [])
        missing = (("successor", {"kind": "accept-as-is", "target": receipt["receipt_id"],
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

    def test_p2_v018_non_delivery_needs_no_consent_but_launches_and_accepts_nothing(self):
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


S6_INDEX = ".agents/domain/index.md"
S6_DOC = ".agents/domain/shop/refund.md"
S6_SOURCE = "src/refund/new.py"
# The row the approved plan of `run_stages(capture="greenfield")` registers.
S6_INDEX_BYTES = (b"# Domain index\n\n| Capability | Doc | Sources |\n|---|---|---|\n"
                  b"| shop.refund | .agents/domain/shop/refund.md | src/refund/**, tests/test_refund.py |\n")


class S6IntegratedDebtTests(unittest.TestCase):
    """S4 integration cases 5-10: a debt left by a partial missing-knowledge repair, through the real host.

    The workspace is one B2 `run_stages` drive stopped at its first documents-only REMEDIATION arm (after the
    post-unit revision, before the source-editing repair); each test works on its own copy of it. Its
    IMPLEMENTATION attempt goes through the real host, so the drive holds a source integration receipt.
    """

    PREPARE_DEBT = True
    (git_run, claim_armed, start_attempt, finish_attempt, submit, replay, view, knowledge, decision, receipt,
     debt_blockers, resolution, assert_not_delivered, arm_request, return_request, replacement,
     claim_replacement, active_boundary, copy_tree) = (SessionlessIntegratedDebtTests.__dict__[name] for name in (
        "git_run", "claim_armed", "start_attempt", "finish_attempt", "submit", "replay", "view", "knowledge",
        "decision", "receipt", "debt_blockers", "resolution", "assert_not_delivered", "arm_request",
        "return_request", "replacement", "claim_replacement", "active_boundary", "copy_tree"))
    non_deliver, reason, refused = (SessionlessIntegratedDebtTests.__dict__[name] for name in (
        "non_deliver", "reason", "refused"))

    @classmethod
    def setUpClass(cls):
        import shutil
        import test_knowledge_candidate_integration as integration
        from test_knowledge_candidate_integration import CandidateIntegrationTests, remove_git_dir

        class Captured(Exception):
            pass

        class Shell(CandidateIntegrationTests):  # local, so discovery never collects it
            def runTest(self):
                pass

        def open_capture(point, stage, root, extra=None):
            if point == "armed" and stage == "REMEDIATION" and sorted(extra["scope"]) == [S6_INDEX, S6_DOC]:
                cls.capture = Path(tempfile.mkdtemp(prefix="s6-debt-capture-")).resolve()
                cls.addClassCleanup(remove_git_dir, cls.capture)
                shutil.copytree(root, cls.capture, dirs_exist_ok=True)
                raise Captured

        def publish_without_completion(root, ref, expected, request, real=integration.publish_transition, **kwargs):
            # N1, checked at submit: the first missing-knowledge publication is tried bare on the real state.
            if cls.unproved is None and request.get("event") == "findings_found" and "completion" in request:
                before = (root / ref).read_bytes()
                try:
                    real(root, ref, expected, {key: value for key, value in request.items() if key != "completion"})
                    refusal = "accepted"
                except CheckError as exc:
                    refusal = str(exc)
                cls.unproved = (refusal, (root / ref).read_bytes() == before)
            return real(root, ref, expected, request, **kwargs)

        def host_implementation(root, state_ref, workflow, path, content):
            from test_runtime_state_publication import OperationsHost, require_operations_module
            for key, value in (("user.name", "Fixture"), ("user.email", "fixture@example.invalid"),
                               ("commit.gpgsign", "false")):
                driver.git_run(root, "config", key, value)
            # `round` keeps these operation IDs apart from the ones each test submits later.
            ctx = {"operations": require_operations_module(driver), "root": root, "workflow": workflow,
                   "state_ref": state_ref, "host": OperationsHost(root), "git": driver.git_run,
                   "revisions": {}, "round": 100}
            started = {**driver.start_attempt(driver.claim_armed(ctx)), "changed_path": path}
            driver.finalize(driver.finish_attempt(started, change=True, integrate=True, content=content),
                            "s6-source", success=True)

        shell, driver = Shell(), cls()
        cls.capture = cls.unproved = None
        try:
            with patch.object(integration, "publish_transition", publish_without_completion):
                shell.run_stages(
                    lifecycle=True, active_v6=True, capture="greenfield", s6="b2", remediation="production",
                    expand_scope=True, remediation_units=True, planning_trace=True, open_capture=open_capture,
                    host_attempt=host_implementation)
        except Captured:
            pass
        finally:
            driver.doCleanups()
            shell.doCleanups()
        if cls.capture is None:
            raise AssertionError("B2 never armed a documents-only REMEDIATION dispatch")

    def s6(self):
        """A private copy, committed clean, with the documents-only repair re-armed on that HEAD."""
        from test_runtime_state_publication import OperationsHost, require_operations_module
        operations = require_operations_module(self)
        root = self.copy_tree(self.capture)
        runtime = root / ".agents/orchestration/runtime"
        state_path, = [path for path in runtime.glob("*.json") if not path.name.startswith(".")]
        workflow = state_path.stem
        for relative in (".knowledge-core-session-binding.json", f"{workflow}-evidence/core-session-binding.json"):
            (runtime / relative).unlink(missing_ok=True)
        for key, value in (("user.name", "Fixture"), ("user.email", "fixture@example.invalid"),
                           ("commit.gpgsign", "false")):
            self.git_run(root, "config", key, value)
        self.git_run(root, "add", "-A", "--", ".")
        self.git_run(root, "commit", "-qm", "Clean tree before the arm", "--allow-empty")
        ctx = {"operations": operations, "root": root, "workflow": workflow,
               "state_ref": state_path.relative_to(root).as_posix(), "host": OperationsHost(root),
               "git": self.git_run, "revisions": {}, "round": 0}
        ctx["boundary"] = self.active_boundary(ctx)
        self.assertEqual((ctx["boundary"]["state"], ctx["boundary"]["allowed_paths"]),
                         ("REMEDIATION", [S6_INDEX, S6_DOC]))
        self.submit(ctx, "s6-rearm", "arm", self.arm_request(ctx, [S6_INDEX, S6_DOC]))
        ctx["boundary"] = self.active_boundary(ctx)
        return ctx

    def debted(self):
        """Only the registry-conforming index is integrated, then the attempt returns `compile_failed`."""
        ctx = self.finish_attempt(self.start_attempt(self.claim_armed(self.s6())), change=True, integrate=True,
                                  content=S6_INDEX_BYTES)
        self.assertEqual(ctx["changed_path"], S6_INDEX)
        self.finalize(ctx, "s6-fail", success=False)
        self.assertEqual(len(self.debt_blockers(self.view(ctx)[0])), 1, self.view(ctx)[0]["blockers"])
        self.assertEqual((ctx["root"] / S6_INDEX).read_bytes(), S6_INDEX_BYTES)
        self.assertFalse((ctx["root"] / S6_DOC).exists())
        return ctx

    def finalize(self, ctx, name, *, success, delta=True):
        request = self.return_request(ctx, success=success, delta=delta)
        response = self.submit(ctx, name, "finalize-return", request)
        self.assertEqual(response["status"], "committed")
        self.assertIs(response["result"]["ordinary_success"], success)
        return request, response

    def settle_unchanged(self, started, name):
        """Finish a repair attempt that keeps the integrated index bytes.

        The registry already says what the plan says, and a byte-only registry edit is refused, so the
        repair delivers an empty delta.
        """
        ctx = self.finish_attempt(started, change=False, integrate=False, content=b"")
        response = self.submit(ctx, f"{name}-integrate", "reconcile-snapshot", {
            "attempt_id": ctx["attempt_id"], "oid": ctx["snapshot"]["oid"],
            "expected_old_oid": ctx["base_oid"], "decision": "integrate"})
        self.assertEqual(response["status"], "committed")
        self.assertEqual((ctx["root"] / S6_INDEX).read_bytes(), S6_INDEX_BYTES)
        return (ctx, *self.finalize(ctx, name, success=True, delta=False))

    def arm_debt(self, ctx):
        """The narrow debt arm: exactly the integrated receipt's path."""
        request = self.arm_request(ctx, [S6_INDEX], debt_refs=[self.receipt(ctx)["receipt_id"]])
        self.assertEqual(self.submit(ctx, "s6-remediation", "arm", request)["status"], "committed")
        boundary = self.active_boundary(ctx)
        self.assertEqual(boundary["allowed_paths"], [S6_INDEX])
        return {**ctx, "boundary": boundary}

    def state(self, ctx):
        return json.loads((ctx["root"] / ctx["state_ref"]).read_text(encoding="utf-8"))

    def assert_settled(self, ctx):
        view = self.view(ctx)[0]
        self.assertEqual(self.debt_blockers(view), [])
        self.assertEqual(view["outstanding_attempt_ids"], [])

    def assert_retained_checks(self, ctx):
        """`context` accepts the integrated index; an unrepaired doc or a retained source edit is stale."""
        core.context(ctx["root"], self.state(ctx))
        for path in (S6_DOC, S6_SOURCE):
            with self.subTest(drift=path):
                target = ctx["root"] / path
                original = target.read_bytes() if target.exists() else None
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes((original or b"") + b"\n# drift\n")
                try:
                    with self.assertRaisesRegex(CheckError, "retained implementation snapshot is stale"):
                        core.context(ctx["root"], self.state(ctx))
                finally:
                    if original is None:
                        target.unlink()
                    else:
                        target.write_bytes(original)
                core.context(ctx["root"], self.state(ctx))

    def test_s6_case_5_10_index_remediation_settles_and_replays(self):
        repair = self.start_attempt(self.claim_armed(self.arm_debt(self.debted())))
        self.assert_retained_checks(repair)
        repair, request, response = self.settle_unchanged(repair, "s6-repair")
        self.assert_settled(repair)
        self.assert_retained_checks(repair)
        before = (repair["root"] / repair["state_ref"]).read_bytes()
        self.assertEqual(self.replay(repair, "s6-repair", "finalize-return", request), response)
        self.assertEqual((repair["root"] / repair["state_ref"]).read_bytes(), before)

    def test_s6_case_6_7_only_the_receipt_union_with_its_arm_evidence_is_admitted(self):
        from test_runtime_state_publication import claim_payload_for_state
        ctx = self.debted()
        receipt = self.receipt(ctx)["receipt_id"]
        before = (ctx["root"] / ctx["state_ref"]).read_bytes()
        only_index = r"must write exactly: \.agents/domain/index\.md$"
        both = r"must write exactly: \.agents/domain/index\.md, \.agents/domain/shop/refund\.md$"
        for paths in ([S6_INDEX, S6_DOC], [S6_DOC]):
            with self.subTest(paths=paths), self.assertRaisesRegex(CheckError, only_index):
                self.arm_request(ctx, paths, debt_refs=[receipt])
        with self.subTest(debt_refs=None), self.assertRaisesRegex(CheckError, both):
            self.arm_request(ctx, [S6_INDEX])
        self.assertEqual((ctx["root"] / ctx["state_ref"]).read_bytes(), before)

        preimage = self.state(ctx)["operation_head"]
        narrow = self.arm_debt(ctx)
        # On a copy, unlink the narrow arm from the operation lineage; every remaining pointer stays valid.
        root = self.copy_tree(narrow["root"])
        state = self.state(narrow)
        payload, _ = claim_payload_for_state(root, narrow["workflow"], narrow["state_ref"])
        self.assertEqual(core.claim_dispatch(root, state, payload)["outcome"], "claimed",
                         "control: with its arm evidence the narrow boundary is claimable")
        with self.assertRaisesRegex(CheckError, both):
            core.claim_dispatch(root, {**state, "operation_head": preimage}, payload)

    def test_s6_n1_accepted_review_cannot_leave_on_findings_found_without_completion(self):
        """N1: without its completion receipt or an advisor route an accepted review is no findings entry."""
        refusal, state_kept = self.unproved
        self.assertIn("Ordinary accepted return differs from proposed event", refusal)
        self.assertTrue(state_kept)

    def test_s6_n2_narrow_debt_arm_refuses_a_boundary_claiming_every_document(self):
        """N2: the recorded arm binds the index receipt only, at claim, resolution and live context."""
        from knowledge_execution_units import current_projection, verify_boundary
        from knowledge_operations import remediation_scope
        from test_knowledge_candidate_integration import _claiming
        from test_runtime_state_publication import claim_payload_for_state
        documents = [S6_INDEX, S6_DOC]
        refusal = "Missing-knowledge repair must write exactly"
        armed = self.arm_debt(self.debted())
        root, workflow = armed["root"], armed["workflow"]
        state = self.state(armed)
        forged, new, _ = _claiming(root, state, state["execution"]["project_knowledge"]["outstanding_boundary"],
                                   documents)
        boundary = core.pointer(root, workflow, new)
        # control: the real lookup of the committed arm still answers with the index receipt alone
        self.assertEqual(remediation_scope(root, forged, boundary), [S6_INDEX])
        payload, _ = claim_payload_for_state(root, workflow, armed["state_ref"])
        claim = core.pointer(root, workflow, payload["claim"])
        from test_runtime_state_publication import pointer_file
        claim = pointer_file(root, f".agents/orchestration/runtime/{workflow}-evidence/s6-n2-claim.json",
                             {**claim, "boundary": new})
        with self.subTest(n2="claim"), self.assertRaisesRegex(CheckError, refusal):
            core.claim_dispatch(root, forged, {"boundary": new, "claim": claim})
        with self.subTest(n2="live context of the open boundary"), self.assertRaisesRegex(CheckError, refusal):
            core.context(root, forged)

        claimed = self.claim_armed(armed)
        state = self.state(claimed)
        forged, new, _ = _claiming(root, state, state["execution"]["project_knowledge"]["outstanding_boundary"],
                                   documents)
        k = forged["execution"]["project_knowledge"]
        boundary = core.pointer(root, workflow, new)
        # `resolve` verifies the claimed boundary with exactly this call.
        with self.subTest(n2="resolution"), self.assertRaisesRegex(CheckError, refusal):
            verify_boundary(root, forged, current_projection(root, forged),
                            core.pointer(root, workflow, boundary["dispatch"]), boundary,
                            core.closed(root, workflow, k), settling=True)

    def test_s6_n2_full_scope_stays_valid_ordinary_and_as_a_debt_union(self):
        """N2 controls: both documents, first as the ordinary repair, then as the union of one failed receipt."""
        ctx = self.start_attempt(self.claim_armed(self.s6()))
        core.context(ctx["root"], self.state(ctx))
        doc = Path(ctx["workspace"]) / S6_DOC
        doc.parent.mkdir(parents=True, exist_ok=True)
        doc.write_text(f"# Refund fixture\n\nChange {ctx['workflow']}. [history](../../../.agents/plans/b07/)\n",
                       encoding="utf-8", newline="\n")
        ctx = self.finish_attempt(ctx, change=True, integrate=True, content=S6_INDEX_BYTES)
        ctx["changed_paths"] = [S6_INDEX, S6_DOC]
        self.finalize(ctx, "s6-fail", success=False)
        receipt = self.receipt(ctx)["receipt_id"]
        request = self.arm_request(ctx, [S6_INDEX, S6_DOC], debt_refs=[receipt])
        self.assertEqual(self.submit(ctx, "s6-remediation", "arm", request)["status"], "committed")
        claimed = self.claim_armed({**ctx, "boundary": self.active_boundary(ctx)})
        self.assertEqual(claimed["boundary"]["allowed_paths"], [S6_INDEX, S6_DOC])
        core.context(claimed["root"], self.state(claimed))

    def test_s6_case_8_a_source_receipt_union_cannot_leave_the_repair(self):
        # No boundary is armed after `debted`; over an armed one, prepare keeps that arm's own debt binding.
        ctx = self.debted()
        state = self.state(ctx)
        k = state["execution"]["project_knowledge"]
        from knowledge_projection import fold
        receipts = fold(k, lambda ref: core.pointer(ctx["root"], ctx["workflow"], ref))["receipts"]
        source, = [rid for rid, receipt in receipts.items() if receipt["paths"] == [S6_SOURCE]]
        before = (ctx["root"] / ctx["state_ref"]).read_bytes()
        with self.assertRaisesRegex(CheckError, "Debt remediation must stay inside"):
            self.arm_request(ctx, [S6_SOURCE], debt_refs=[source])
        self.assertEqual((ctx["root"] / ctx["state_ref"]).read_bytes(), before)

    def retried_after_undelivered_index(self):
        """Attempt 1 integrates the approved row and closes `not_delivered`; the retry is claimed and started,
        so its own preflight already holds that row."""
        first = self.finish_attempt(self.start_attempt(self.claim_armed(self.s6())), change=True,
                                    integrate=True, content=S6_INDEX_BYTES)
        self.assertEqual(self.non_deliver(first)["status"], "committed")
        self.submit(first, "s6-retry-arm", "arm", self.arm_request(first, [S6_INDEX, S6_DOC]))
        first["boundary"] = self.active_boundary(first)
        retry = self.start_attempt(self.claim_armed(first))
        preflight = core.pointer(retry["root"], retry["workflow"], retry["boundary"]["preflight"])
        self.assertIn(S6_DOC, json.dumps(preflight["actual_registry"]), "the preflight must hold the row")
        return retry

    def test_s6_cr004_retry_that_only_reformats_the_index_is_refused_until_restored(self):
        for success in (True, False):
            with self.subTest(success=success):
                ctx = self.finish_attempt(self.retried_after_undelivered_index(), change=True,
                                          integrate=True, content=S6_INDEX_BYTES + b"\n")
                index = ctx["root"] / S6_INDEX
                self.assertEqual(index.read_bytes(), S6_INDEX_BYTES + b"\n")
                error = self.refused(ctx, "drift", "finalize-return",
                                     self.return_request(ctx, success=success), recorded=True)
                self.assertEqual(error.code, "registry_conflict")
                self.assertIn("Registry bytes changed after preflight", str(error))
                index.write_bytes(S6_INDEX_BYTES)
                self.finalize(ctx, "s6-restored", success=success)

    def test_s6_case_9_replacement_claim_keeps_the_narrow_scope_and_arm_binding(self):
        held = self.claim_armed(self.arm_debt(self.debted()))
        before = (held["root"] / held["state_ref"]).read_bytes()
        for paths in ([S6_INDEX, S6_DOC], [S6_DOC]):
            with self.subTest(paths=paths), self.assertRaises(CheckError):
                self.arm_request(held, paths)
        self.assertEqual((held["root"] / held["state_ref"]).read_bytes(), before)
        self.assertEqual(len(self.debt_blockers(self.view(held)[0])), 1)
        payload = self.replacement(held)  # no debt_refs: the claim inherits the binding
        replaced = self.claim_replacement(held, "s6-replace", payload)
        self.assertEqual(replaced["boundary"]["allowed_paths"], [S6_INDEX])
        self.assert_not_delivered(held)
        self.assertEqual(len(self.debt_blockers(self.view(replaced)[0])), 1)
        replaced, request, response = self.settle_unchanged(self.start_attempt(replaced), "s6-replaced")
        self.assert_settled(replaced)
        after = (replaced["root"] / replaced["state_ref"]).read_bytes()
        self.assertEqual(self.replay(replaced, "s6-replace", "claim", payload)["result"]["attempt_id"],
                         replaced["attempt_id"])
        self.assertEqual(self.replay(replaced, "s6-replaced", "finalize-return", request), response)
        self.assertEqual((replaced["root"] / replaced["state_ref"]).read_bytes(), after)


if __name__ == "__main__":
    unittest.main()
