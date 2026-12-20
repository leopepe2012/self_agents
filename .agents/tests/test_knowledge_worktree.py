"""Legacy worktree-lease identity reader, per-record CAS and ordinary acceptance identity regression."""
import hashlib
import json
import shutil
import stat
import subprocess
import sys
import tempfile
import time
import types
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import knowledge_worktree as lease
import knowledge_core as core
import knowledge_activation as activation
from check_knowledge_targets import CheckError, digest_bytes
from knowledge_bootstrap import canonical_bytes
from workflow_definition import default_live_enabled

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"


class WorktreeLeaseTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        subprocess.run(["git", "init", "-q", str(self.root)], check=True)
        (self.root / ".git/info/exclude").write_text(".agents/orchestration/runtime/\n", encoding="utf-8")
        self.runtime = self.root / ".agents/orchestration/runtime"
        self.runtime.mkdir(parents=True)
        self.first = {"ref": ".agents/orchestration/runtime/w1-evidence/boundary.json", "sha256": "a"*64}
        self.second = {"ref": ".agents/orchestration/runtime/w2-evidence/boundary.json", "sha256": "b"*64}

    def test_require_parent_idle_is_per_workflow(self):
        lease.require_parent_idle(self.root, "w1")
        marker = self.runtime / "w1-evidence/core-parent-live.json"
        marker.parent.mkdir(parents=True)
        marker.write_text("{}", encoding="utf-8")
        with self.assertRaises(CheckError):
            lease.require_parent_idle(self.root, "w1")
        lease.require_parent_idle(self.root, "w2")

    def test_p1_v005_foreign_live_parent_marker_does_not_fence_another_workflow(self):
        marker = self.runtime / "w1-evidence/core-parent-live.json"
        marker.parent.mkdir(parents=True, exist_ok=True)
        marker.write_text("{}", encoding="utf-8")
        with self.assertRaises(CheckError):
            lease.require_parent_idle(self.root, "w1")
        lease.require_parent_idle(self.root, "w2")

    def test_p1_v008_retained_idle_guard_blocks_live_parent_marker_per_workflow(self):
        lease.require_parent_idle(self.root, "w1")
        marker = self.runtime / "w1-evidence/core-parent-live.json"
        marker.parent.mkdir(parents=True, exist_ok=True)
        marker.write_text("{}", encoding="utf-8")
        with self.assertRaises(CheckError):
            lease.require_parent_idle(self.root, "w1")
        lease.require_parent_idle(self.root, "w2")

    def test_identity_is_exact_and_stale_state_publish_is_rejected(self):
        self.assertEqual(lease.identity("w1", self.first),
                         {"contract": "knowledge-core-worktree-lease/v1", "workflow_id": "w1", "boundary": self.first})
        with self.assertRaises(CheckError):
            lease.identity("w1", self.second)
        for retired in ("acquire", "release", "require_owner", "require_free"):
            self.assertFalse(hasattr(lease, retired), retired)
        from test_runtime_state_publication import submit_request
        ref = ".agents/orchestration/runtime/w1.json"
        state = {
            "workflow_id": "w1", "workflow_name": "wf_feature_development",
            "workflow_definition_version": 6, "current_state": "IMPLEMENTATION",
            "active_agent": "implementer", "status": "running",
            "execution": {"project_knowledge": {
                "mode": "knowledge-v2",
                "adoption_ref": "workflow-definition:6/default-knowledge-v2"}},
        }
        raw = canonical_bytes(state)
        (self.root / ".agents/orchestration/runtime/w1-evidence").mkdir(parents=True, exist_ok=True)
        (self.root / ref).write_bytes(raw)
        def candidate(root, value):
            return value["execution"]["project_knowledge"], "w1"
        armed = {"outstanding_boundary": self.first,
                 "mode": "knowledge-v2",
                 "adoption_ref": "workflow-definition:6/default-knowledge-v2"}
        request = {
            "dispatch": {"ref": "dispatch.json", "sha256": "a" * 64},
            "allowed_paths": ["src/a.py"], "boundary": self.first,
            "baseline": {"ref": "baseline.json", "sha256": "b" * 64},
            "preflight": {"ref": "preflight.json", "sha256": "c" * 64},
        }
        with patch.object(activation, "candidate", side_effect=candidate), \
                patch.object(activation, "pointer"), \
                patch.object(activation, "arm", return_value={"project_knowledge": armed}):
            response = submit_request(self.root, "w1", digest_bytes(raw), "w1:arm-1", "arm", request)
            out = response["result"]
            published = (self.root / ref).read_bytes()
            with self.assertRaises(CheckError):
                submit_request(self.root, "w1", digest_bytes(raw), "w1:arm-2", "arm", request)
            self.assertEqual((self.root / ref).read_bytes(), published)
        self.assertEqual(digest_bytes((self.root / ref).read_bytes()), out["state_sha256"])
        # A publication neither creates nor requires a worktree-wide lease.
        self.assertFalse((self.root / lease.REF).exists())


class HarnessOccupantTests(unittest.TestCase):
    """Exercise the real shared guard and exact owner checks without a live OMP session."""
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        subprocess.run(["git", "init", "-q", str(self.root)], check=True)
        (self.root / ".git/info/exclude").write_text(".agents/orchestration/runtime/\n", encoding="utf-8")
        subprocess.run(["git", "-C", str(self.root), "-c", "user.name=Fixture",
                        "-c", "user.email=fixture@example.invalid", "commit", "--allow-empty",
                        "-qm", "anchor"], check=True)
        linked = self.root / "linked"
        subprocess.run(["git", "-C", str(self.root), "worktree", "add", "--detach", str(linked)],
                       check=True, capture_output=True)
        self.root = linked
        self.runtime = linked / ".agents/orchestration/runtime"
        self.runtime.mkdir(parents=True)

    def state_for(self, workflow):
        folder = self.runtime / (workflow + "-evidence")
        folder.mkdir(parents=True, exist_ok=True)
        git_dir = Path((self.root / ".git").read_text().strip().removeprefix("gitdir: ")).resolve()
        common_dir = (git_dir / (git_dir / "commondir").read_text().strip()).resolve()
        raw = canonical_bytes({"worktree": str(self.root.resolve()), "git_dir": str(git_dir), "common_dir": str(common_dir)})
        identity_path = folder / "core-worktree-identity.json"
        identity_path.write_bytes(raw)
        identity = {"ref": identity_path.relative_to(self.root).as_posix(), "sha256": digest_bytes(raw)}
        state = {"workflow_id": workflow, "current_state": "COMPLETED",
                 "workflow_definition_version": 6, "workflow_name": "wf_feature_development",
                 "execution": {"project_knowledge": {"contract_profile": "knowledge-core/harness-v1",
                                                     "worktree_identity": identity}}}
        (self.runtime / (workflow + ".json")).write_bytes(canonical_bytes(state))
        return state

    def test_p1_v013_retained_harness_profile_ignores_legacy_checkout_bytes(self):
        state = self.state_for("w1")
        occupant = self.runtime / ".knowledge-core-worktree-occupant.json"
        binding = self.runtime / "w1-evidence/core-session-binding.json"
        occupant.write_bytes(b"{foreign legacy bytes")
        binding.write_bytes(b"{legacy binding bytes")
        occupant_before, binding_before = occupant.read_bytes(), binding.read_bytes()
        lease.require_parent_idle(self.root, "w1")
        self.assertEqual(state["execution"]["project_knowledge"]["contract_profile"],
                         "knowledge-core/harness-v1")
        self.assertEqual(occupant.read_bytes(), occupant_before)
        self.assertEqual(binding.read_bytes(), binding_before)

class OrdinaryIndexTests(unittest.TestCase):
    def test_acceptance_requires_unique_matching_index_and_report(self):
        dispatch = {"dispatch_id": "d", "agent": "implementer", "variant": "v"}
        request = {"return": {"ref": "result"}, "acceptance": {"ref": "acceptance"}}
        entry = {"result_contract": "result-contract/v1", **dispatch,
                 "result_ref": "result", "acceptance_ref": "acceptance"}
        state = {"metadata": {"raw_context": {"agent_outputs": [entry]}}}
        report = {"schema": {"outcome": "valid"}}
        with patch.object(core, "pointer", return_value=report):
            core.indexed_acceptance(Path("."), state, "w", dispatch, request, report)
            state["metadata"]["raw_context"]["agent_outputs"].append(entry)
            with self.assertRaises(CheckError):
                core.indexed_acceptance(Path("."), state, "w", dispatch, request, report)
        state["metadata"]["raw_context"]["agent_outputs"] = [entry]
        with patch.object(core, "pointer", return_value={}):
            with self.assertRaises(CheckError):
                core.indexed_acceptance(Path("."), state, "w", dispatch, request, report)



class SameDirectoryParityTests(unittest.TestCase):
    @staticmethod
    def stat(ino, dev=7, mode=stat.S_IFDIR):
        return types.SimpleNamespace(st_mode=mode, st_ino=ino, st_dev=dev)

    def same(self, left, right, *, name="nt", values=None):
        fake = types.SimpleNamespace(name=name, stat=lambda path: values[path])
        with patch.object(lease, "os", fake):
            return lease.same_directory(left, right)

    def test_vp016_matches_js_identity_rule(self):
        with tempfile.TemporaryDirectory() as left, tempfile.TemporaryDirectory() as right:
            zero = {left: self.stat(0), right: self.stat(0)}
            equal = {left: self.stat(5), right: self.stat(5)}
            file_leaf = {left: self.stat(5), right: self.stat(5, mode=stat.S_IFREG)}
            self.assertFalse(self.same(left, right, values=zero))
            self.assertTrue(self.same(left, right, values=equal))
            self.assertFalse(self.same(left, "relative", values=equal))
            self.assertFalse(self.same(None, right, values=equal))
            self.assertFalse(self.same(left, right, values=file_leaf))
            self.assertFalse(self.same(left, right, name="posix", values=equal))
            self.assertTrue(self.same(left, left, values=zero))


HOLDER_SCRIPT = """
import sys
from pathlib import Path
sys.path.insert(0, sys.argv[1])
from runtime_state_publication import publication_guard
with publication_guard(Path(sys.argv[2])):
    print("held", flush=True)
    sys.stdin.readline()
"""


CONTENDER_SCRIPT = """
import contextlib, json, os, sys
from pathlib import Path
sys.path.insert(0, sys.argv[1])
import runtime_state_publication as publication

root, workflow, expected, token, role, ready = (Path(sys.argv[2]), sys.argv[3], sys.argv[4],
                                                sys.argv[5], sys.argv[6], Path(sys.argv[7]))
real_guard = publication.publication_guard
original_stderr = sys.stderr
gated = {"done": False}
pending = {}

@contextlib.contextmanager
def contender_guard(target, **kwargs):
    # Hold the contender before guard acquisition, then release on the parent's pipe event.
    if not gated["done"]:
        gated["done"] = True
        ready.write_text("ready\\n", encoding="ascii")
        print("ready", file=original_stderr, flush=True)
        sys.stdin.readline()
    for path, raw in pending.items():
        path.write_bytes(raw)
    pending.clear()
    with real_guard(target, **kwargs):
        print("guard-acquired", file=original_stderr, flush=True)
        yield

publication.publication_guard = contender_guard
try:
    if role == "abandon":
        import knowledge_operations as operations
        import knowledge_process as process
        root_path = root.resolve()
        capability = "a" * 64
        envelope = {"capability": capability, "root": str(root_path), "actor": {"kind": "main"},
                    "method": "tester-stage", "params": {"argv": [
                        "abandon", "--workflow-id", workflow, "--cycle-token", token,
                        "--expected-state-sha256", expected]}}
        call = operations._serve_request(root_path, process.host_identity(os.getppid()),
                                         capability.encode(), json.dumps(envelope).encode())["result"]
        print(json.dumps(call["output"]))
        raise SystemExit(call["exit_code"])
    from check_knowledge_targets import digest_bytes
    from knowledge_bootstrap import canonical_bytes
    import knowledge_core
    from knowledge_activation import publish_update
    ref = f".agents/orchestration/runtime/{workflow}.json"
    evidence = f".agents/orchestration/runtime/{workflow}-evidence/"
    def write(name, value):
        raw = value if isinstance(value, bytes) else canonical_bytes(value)
        target = root / (evidence + name)
        pending[target] = raw
        return {"ref": evidence + name, "sha256": digest_bytes(raw)}
    state = json.loads((root / ref).read_text(encoding="utf-8"))
    dispatch = {"result_contract": "result-contract/v1", "dispatch_id": "race-arm-1",
        "invocation_kind": "workflow", "agent": "tester", "variant": "tester.pre",
        "workflow_id": workflow, "current_state": "PRE_IMPLEMENT_TESTING",
        "allowed_events": ["baseline_ready", "pre_testing_blocked"],
        "mutation_boundary": {"ownership": "test_only", "write_intent": "test_artifacts",
                              "baseline_required": True},
        "agent_config": {"runtime": "omp", "model": "fixture", "repository_root": str(root)}}
    request = {"dispatch": write("race-arm-dispatch.json", dispatch), "allowed_paths": []}
    real_pointer = knowledge_core.pointer
    def memory_dispatch(root, workflow, value, **kwargs):
        if value == request["dispatch"]:
            return dispatch
        return real_pointer(root, workflow, value, **kwargs)
    knowledge_core.pointer = memory_dispatch
    try:
        proposal = knowledge_core.prepare(root, state, request)
    finally:
        knowledge_core.pointer = real_pointer
    for field in ("baseline", "preflight"):
        request[field] = write("race-arm-" + field + ".json", proposal[field])
    request["boundary"] = write("race-arm-boundary.json",
        {**proposal["boundary"], "baseline": request["baseline"], "preflight": request["preflight"]})
    import knowledge_operations as operations
    import knowledge_process as process
    capability = "a" * 64
    root_path = root.resolve()
    envelope = {"capability": capability, "root": str(root_path), "actor": {"kind": "main"},
                "method": "submit", "params": {
                    "workflow_id": workflow, "expected_revision": expected,
                    "operation_id": f"{workflow}:race-arm", "action": "arm",
                    "payload": request}}
    operations._serve_request(root_path, process.host_identity(os.getppid()),
                              capability.encode(), json.dumps(envelope).encode("utf-8"))
    print(json.dumps({"armed": True}))
except SystemExit:
    raise
except Exception as exc:
    print(json.dumps({"armed": False, "error": str(exc), "error_type": type(exc).__name__}))
    raise SystemExit(2)
"""


@unittest.skipUnless(default_live_enabled(), "S retirement races require active v6")
class CrossProcessRetirementTests(unittest.TestCase):
    """AC-001/002/003/007: the shared publication guard serializes S retirement.

    The fixture is a genuinely bootstrapped S delivery captured immediately
    after an unused PRE open, under the fixture-local writer switch (children
    included). Real subprocesses contend for the same guard and state CAS; no
    sleep-based ordering is used.
    """

    @classmethod
    def setUpClass(cls):
        from test_knowledge_candidate_integration import core_lifecycle_captures
        cls.capture = core_lifecycle_captures(s_limits={})["s_pre_open_pre_implement_testing"]

    def setUp(self):
        from test_knowledge_candidate_integration import remove_git_dir, s_writer_enabled
        from test_check_knowledge_targets import WORKFLOW_ID
        guard = s_writer_enabled()
        guard.__enter__()
        self.addCleanup(guard.__exit__, None, None, None)
        self.root = Path(tempfile.mkdtemp(prefix="s-retirement-race-")).resolve()
        self.addCleanup(remove_git_dir, self.root)
        shutil.copytree(self.capture, self.root, dirs_exist_ok=True)
        self.workflow = WORKFLOW_ID
        self.state_path = self.root / f".agents/orchestration/runtime/{self.workflow}.json"
        opened = subprocess.run(self.stage_command("open",
                                 "--root", str(self.root), "--workflow-id", self.workflow,
                                 "--now", "2026-10-24T12:00:00+00:00",
                                 "--case-id", "VP-001", "--requirement-id", "REQ-001"),
                                capture_output=True, text=True, encoding="utf-8", timeout=120)
        self.assertEqual(opened.returncode, 0, opened.stdout + opened.stderr)
        state = json.loads(self.state_path.read_text(encoding="utf-8"))
        self.token = state["execution"]["dispatch_return"]["cycle_token"]
        self.sha = hashlib.sha256(self.state_path.read_bytes()).hexdigest()

    @staticmethod
    def stage_command(*args):
        handler = (
            "import json, os, sys\n"
            "from pathlib import Path\n"
            "sys.path.insert(0, sys.argv[1])\n"
            "import knowledge_operations as operations\n"
            "argv = sys.argv[2:]\n"
            "root_arg = None\n"
            "bridge = [argv[0]]\n"
            "index = 1\n"
            "while index < len(argv):\n"
            "    if argv[index] == '--root':\n"
            "        root_arg = argv[index + 1]\n"
            "        index += 2\n"
            "        continue\n"
            "    bridge.append(argv[index])\n"
            "    index += 1\n"
            "import knowledge_process as process\n"
            "root = Path(root_arg).resolve()\n"
            "capability = 'a' * 64\n"
            "envelope = {'capability': capability, 'root': str(root), 'actor': {'kind': 'main'},\n"
            "            'method': 'tester-stage', 'params': {'argv': bridge}}\n"
            "call = operations._serve_request(root, process.host_identity(os.getppid()),\n"
            "                                capability.encode(), json.dumps(envelope).encode())\n"
            "result = call['result']\n"
            "print(json.dumps(result['output']))\n"
            "raise SystemExit(result['exit_code'])\n"
        )
        return [sys.executable, "-c", handler, str(SCRIPTS), *args]

    def abandon_command(self, token, sha):
        return self.stage_command("abandon",
                "--root", str(self.root), "--workflow-id", self.workflow,
                "--cycle-token", token, "--expected-state-sha256", sha)

    def abandon(self, token, sha):
        return subprocess.run(self.abandon_command(token, sha), capture_output=True,
                              text=True, encoding="utf-8", timeout=120)

    def knowledge(self):
        return json.loads(self.state_path.read_text(encoding="utf-8"))["execution"]["project_knowledge"]

    def test_held_guard_blocks_marker_publication_and_retirement(self):
        # Native publication contention is exercised through the committed guard in
        # test_knowledge_core_task_guard.mjs (s_native_publication); this is the unused-PRE retirement race only.
        holder = subprocess.Popen([sys.executable, "-c", HOLDER_SCRIPT, str(SCRIPTS), str(self.state_path)],
                                  stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                  text=True, encoding="utf-8")
        try:
            self.assertEqual(holder.stdout.readline().strip(), "held")
            before = self.state_path.read_bytes()
            refused = self.abandon(self.token, self.sha)
            self.assertNotEqual(refused.returncode, 0, refused.stdout + refused.stderr)
            self.assertEqual(self.state_path.read_bytes(), before)
            self.assertFalse(self.knowledge().get("tester_abandonments"))
        finally:
            holder.stdin.write("release\n")
            holder.stdin.flush()
            _, holder_stderr = holder.communicate(timeout=60)
        self.assertEqual(holder.returncode, 0, holder_stderr)
        committed = self.abandon(self.token, self.sha)
        self.assertEqual(committed.returncode, 0, committed.stdout + committed.stderr)
        knowledge = self.knowledge()
        self.assertEqual(len(knowledge["tester_abandonments"]), 1)
        self.assertNotIn("tester_open", knowledge)

    def test_concurrent_abandon_commits_once_then_replay_and_stale_token_refuse(self):
        first = self.contender("abandon")
        second = self.contender("abandon")
        results = [self.release(first), self.release(second)]
        codes = sorted(project.returncode for project in (first, second))
        self.assertEqual(codes, [0, 2], results)
        self.assertTrue(all("guard-acquired" in result[1] for result in results))
        self.assertIn("Stale runtime state; reload before publication",
                      json.loads(results[1][0])["errors"][0])
        knowledge = self.knowledge()
        self.assertEqual(len(knowledge["tester_abandonments"]), 1)
        self.assertEqual(knowledge["tester_abandonments"][0]["cycle_token"], self.token)
        # The exact lost-acknowledgement replay is a no-op, never a second record.
        replay = self.abandon(self.token, self.sha)
        self.assertEqual(replay.returncode, 0, replay.stdout + replay.stderr)
        self.assertEqual(json.loads(replay.stdout)["outcome"], "already_abandoned")
        self.assertEqual(len(self.knowledge()["tester_abandonments"]), 1)
        # Open a fresh replacement token, then prove the retired token is inert.
        opened = subprocess.run(self.stage_command("open",
                                 "--root", str(self.root), "--workflow-id", self.workflow,
                                 "--now", "2026-10-24T12:00:00+00:00",
                                 "--case-id", "VP-001", "--requirement-id", "REQ-001"),
                                capture_output=True, text=True, encoding="utf-8", timeout=120)
        self.assertEqual(opened.returncode, 0, opened.stdout + opened.stderr)
        replacement = json.loads(opened.stdout)["cycle_token"]
        self.assertNotEqual(replacement, self.token)
        before = self.state_path.read_bytes()
        stale = self.abandon(self.token, hashlib.sha256(before).hexdigest())
        self.assertNotEqual(stale.returncode, 0, stale.stdout + stale.stderr)
        self.assertEqual(self.state_path.read_bytes(), before)
        state = json.loads(self.state_path.read_text(encoding="utf-8"))
        self.assertEqual(state["execution"]["dispatch_return"]["cycle_token"], replacement)

    def prepare_proposal(self):
        from check_knowledge_targets import digest_bytes
        from knowledge_bootstrap import canonical_bytes
        from knowledge_core import prepare
        evidence = f".agents/orchestration/runtime/{self.workflow}-evidence/"
        def write(name, value):
            raw = canonical_bytes(value)
            target = self.root / (evidence + name)
            target.write_bytes(raw)
            return {"ref": evidence + name, "sha256": digest_bytes(raw)}
        state = json.loads(self.state_path.read_text(encoding="utf-8"))
        dispatch = {"result_contract": "result-contract/v1", "dispatch_id": "vp003-arm-1",
            "invocation_kind": "workflow", "agent": "tester", "variant": "tester.pre",
            "workflow_id": self.workflow, "current_state": "PRE_IMPLEMENT_TESTING",
            "allowed_events": ["baseline_ready", "pre_testing_blocked"],
            "mutation_boundary": {"ownership": "test_only", "write_intent": "test_artifacts",
                                  "baseline_required": True},
            "agent_config": {"runtime": "omp", "model": "fixture", "repository_root": str(self.root)}}
        request = {"dispatch": write("vp003-dispatch.json", dispatch), "allowed_paths": []}
        proposal = prepare(self.root, state, request)
        for field in ("baseline", "preflight"):
            request[field] = write("vp003-" + field + ".json", proposal[field])
        armed = {**proposal["boundary"], "baseline": request["baseline"],
                 "preflight": request["preflight"]}
        return proposal, armed, write

    def test_vp003_retained_orphan_arm_blocks_abandon_and_idle(self):
        from knowledge_transition import settled_frontier
        _, armed, write = self.prepare_proposal()
        write("orphan-arm.json", armed)
        idle_refused = False
        try:
            settled_frontier(self.root, json.loads(self.state_path.read_text(encoding="utf-8")))
        except (CheckError, ValueError):
            idle_refused = True
        before = self.state_path.read_bytes()
        result = self.abandon(self.token, self.sha)
        self.assertTrue(idle_refused,
                        "shared idle proof treated the retained orphan arm as idle; abandon="
                        + result.stdout + result.stderr)
        self.assertNotEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(self.state_path.read_bytes(), before)
        self.assertFalse(self.knowledge().get("tester_abandonments"))

    def test_vp003_prepare_only_proposal_allows_abandon(self):
        proposal, _, write = self.prepare_proposal()
        write("proposal-boundary.json", proposal["boundary"])
        before = self.state_path.read_bytes()
        result = self.abandon(self.token, self.sha)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(len(self.knowledge()["tester_abandonments"]), 1)
        self.assertNotEqual(self.state_path.read_bytes(), before)

    READY_TIMEOUT = 60

    @staticmethod
    def _reap(process):
        if process.poll() is None:
            process.kill()
        try:
            process.wait(timeout=15)
        except subprocess.TimeoutExpired:
            process.kill()
            try:
                process.wait(timeout=15)
            except subprocess.TimeoutExpired:
                pass
        for stream in (process.stdin, process.stdout, process.stderr):
            if stream is not None:
                try:
                    stream.close()
                except (OSError, ValueError):
                    pass

    def _await_ready(self, process, ready, role):
        deadline = time.monotonic() + self.READY_TIMEOUT
        while not ready.exists() and process.poll() is None and time.monotonic() < deadline:
            time.sleep(0.05)
        if ready.exists():
            return
        if process.poll() is None:
            process.kill()
        try:
            stdout, stderr = process.communicate(timeout=15)
        except subprocess.TimeoutExpired:
            process.kill()
            try:
                stdout, stderr = process.communicate(timeout=5)
            except subprocess.TimeoutExpired:
                stdout, stderr = "", ""
        self.fail(f"contender {role!r} did not signal readiness; exit={process.returncode}; "
                  f"stdout={stdout!r}; stderr={stderr!r}")

    def contender(self, role):
        ready_dir = Path(tempfile.mkdtemp(prefix="s-retirement-ready-"))
        self.addCleanup(shutil.rmtree, ready_dir, True)
        ready = ready_dir / f"{role}.ready"
        process = subprocess.Popen([sys.executable, "-c", CONTENDER_SCRIPT, str(SCRIPTS),
                                    str(self.root), self.workflow, self.sha, self.token, role,
                                    str(ready)],
                                   stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                   stderr=subprocess.PIPE, text=True, encoding="utf-8")
        self.addCleanup(self._reap, process)
        self._await_ready(process, ready, role)
        return process

    @staticmethod
    def release(process):
        process.stdin.write("go\n")
        process.stdin.flush()
        try:
            return process.communicate(timeout=180)
        except subprocess.TimeoutExpired:
            if process.poll() is None:
                process.kill()
            try:
                process.communicate(timeout=15)
            except subprocess.TimeoutExpired:
                pass
            raise

    def assert_one_mutation(self, state):
        knowledge = state["execution"]["project_knowledge"]
        retired = len(knowledge.get("tester_abandonments", []))
        armed = knowledge.get("outstanding_boundary") is not None
        self.assertEqual(retired + int(armed), 1)
        if retired:
            self.assertFalse(armed)
            self.assertNotIn("dispatch_return", state["execution"])
            self.assertNotIn("stage_clock", state["execution"])
        else:
            self.assertTrue(armed)
            self.assertEqual(state["execution"]["dispatch_return"]["cycle_token"], self.token)
        checked = subprocess.run([sys.executable, str(SCRIPTS / "validate_runtime_state.py"),
                                  "--root", str(self.root), "--state", str(self.state_path)],
                                 capture_output=True, text=True, encoding="utf-8", timeout=120)
        self.assertEqual(checked.returncode, 0, checked.stdout + checked.stderr)

    def test_abandon_released_first_then_arm_commits_one_mutation(self):
        abandon = self.contender("abandon")
        arm = self.contender("arm")
        abandoned = self.release(abandon)
        armed = self.release(arm)
        self.assertEqual(abandon.returncode, 0, abandoned)
        self.assertEqual(arm.returncode, 2, armed)
        self.assertIn("guard-acquired", abandoned[1])
        self.assertIn("guard-acquired", armed[1])
        self.assertEqual(json.loads(armed[0])["error_type"], "OperationError")
        self.assertIn("Reload workflow before submitting", json.loads(armed[0])["error"])
        state = json.loads(self.state_path.read_text(encoding="utf-8"))
        self.assertEqual(len(state["execution"]["project_knowledge"]["tester_abandonments"]), 1)
        self.assertIsNone(state["execution"]["project_knowledge"].get("outstanding_boundary"))
        self.assert_one_mutation(state)

    def test_arm_released_first_then_abandon_commits_one_mutation(self):
        abandon = self.contender("abandon")
        arm = self.contender("arm")
        armed = self.release(arm)
        abandoned = self.release(abandon)
        self.assertEqual(arm.returncode, 0, armed)
        self.assertEqual(abandon.returncode, 2, abandoned)
        self.assertIn("guard-acquired", armed[1])
        self.assertIn("guard-acquired", abandoned[1])
        self.assertIn("Stale runtime state; reload before publication",
                      json.loads(abandoned[0])["errors"][0])
        state = json.loads(self.state_path.read_text(encoding="utf-8"))
        self.assertEqual(state["execution"]["project_knowledge"].get("tester_abandonments"), None)
        self.assertIsNotNone(state["execution"]["project_knowledge"]["outstanding_boundary"])
        self.assert_one_mutation(state)


class SnapshotIntegrationTests(unittest.TestCase):
    def require_snapshot_module(self):
        import importlib
        import importlib.util
        spec = importlib.util.find_spec("knowledge_snapshot")
        self.assertIsNotNone(
            spec,
            "planned_missing_contract: approved knowledge_snapshot immutable commit handoff module is missing",
        )
        return importlib.import_module("knowledge_snapshot")

    @staticmethod
    def git(root, *arguments):
        result = subprocess.run(["git", *arguments], cwd=root, capture_output=True,
                                text=True, encoding="utf-8")
        if result.returncode != 0:
            raise AssertionError(f"git {' '.join(arguments)} failed: {result.stdout}{result.stderr}")
        return result.stdout.strip()

    def repository(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        root = Path(temporary.name).resolve()
        self.git(root, "init", "-q")
        self.git(root, "config", "user.name", "Fixture")
        self.git(root, "config", "user.email", "fixture@example.invalid")
        self.git(root, "config", "core.autocrlf", "false")
        self.git(root, "config", "commit.gpgsign", "false")
        branch = self.git(root, "symbolic-ref", "--short", "HEAD")
        target_ref = f"refs/heads/{branch}"
        source = root / "src" / "x.py"
        source.parent.mkdir(parents=True, exist_ok=True)
        source.write_bytes(b"base\n")
        self.git(root, "add", "src/x.py")
        self.git(root, "commit", "-qm", "base")
        base_oid = self.git(root, "rev-parse", "HEAD")
        return root, target_ref, base_oid

    @staticmethod
    def write(root, relative, payload):
        target = Path(root) / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(payload)

    @staticmethod
    def scope(role="implementer", allowed=("src/x.py",), kinds=None):
        return {"role": role, "allowed_paths": list(allowed),
                "path_kinds": dict(kinds or {"src/x.py": "production"})}

    def prepared(self, module, attempt_id="attempt-1"):
        root, target_ref, base_oid = self.repository()
        workspace = module.provision(root, attempt_id, target_ref, base_oid)["workspace"]
        self.assertEqual(workspace["attempt_id"], attempt_id)
        self.assertEqual(workspace["target_ref"], target_ref)
        self.assertEqual(workspace["base_oid"], base_oid)
        workspace_path = Path(workspace["path"])
        self.assertTrue(workspace_path.is_absolute())
        self.assertNotEqual(workspace_path.resolve(), root)
        self.assertEqual(self.git(workspace_path, "rev-parse", "HEAD"), base_oid)
        return root, target_ref, base_oid, workspace, workspace_path

    @staticmethod
    def frozen(module, root, workspace, workspace_path, payload=b"v1\n"):
        SnapshotIntegrationTests.write(workspace_path, "src/x.py", payload)
        snapshot = module.freeze(root, workspace)["snapshot"]
        return snapshot

    def test_p1_v008_integrate_only_checked_snapshot_and_retire_workspace(self):
        module = self.require_snapshot_module()
        root, target_ref, base_oid, workspace, workspace_path = self.prepared(module)
        snapshot = self.frozen(module, root, workspace, workspace_path)
        self.assertEqual(snapshot["attempt_id"], "attempt-1")
        self.assertEqual(snapshot["target_ref"], target_ref)
        self.assertEqual(snapshot["base_oid"], base_oid)
        self.assertNotEqual(snapshot["oid"], base_oid)
        self.assertEqual(self.git(root, "cat-file", "-t", snapshot["oid"]), "commit")
        self.assertEqual(self.git(root, "rev-parse", target_ref), base_oid)

        approved = self.scope()
        validation = module.validate_scope(root, snapshot, approved, "implementer")
        self.assertEqual(validation, {"disposition": "approved", "reasons": []})
        # Late writes after validation are never staged or integrated.
        self.write(workspace_path, "src/x.py", b"v2\n")
        self.write(workspace_path, "src/late.py", b"late\n")
        integrated = module.integrate(root, snapshot, approved, "implementer", base_oid)
        self.assertEqual(integrated["disposition"], "integrated")
        self.assertEqual(integrated["oid"], snapshot["oid"])
        self.assertEqual(integrated["base_oid"], base_oid)
        self.assertEqual(integrated["target_oid"], snapshot["oid"])
        self.assertEqual(self.git(root, "rev-parse", target_ref), snapshot["oid"])
        self.assertEqual((root / "src/x.py").read_bytes(), b"v1\n")
        self.assertFalse((root / "src/late.py").exists())
        self.assertEqual(self.git(root, "status", "--porcelain"), "")

        retired = module.retire(root, workspace, "integrated")
        self.assertEqual(retired["attempt_id"], "attempt-1")
        self.assertTrue(retired["retired"])
        self.assertEqual(retired["disposition"], "integrated")
        self.assertEqual(Path(retired["path"]).resolve(), workspace_path.resolve())
        repeated = module.retire(root, workspace, "integrated")
        self.assertTrue(repeated["retired"])
        with self.assertRaises(CheckError) as closed:
            module.freeze(root, workspace)
        self.assertEqual(closed.exception.code, "workspace_retired")

    def test_p1_v008_retire_interrupted_keeps_workspace_bytes_visible(self):
        module = self.require_snapshot_module()
        root, _, base_oid, workspace, workspace_path = self.prepared(module, "attempt-interrupted")
        snapshot = self.frozen(module, root, workspace, workspace_path, b"partial\n")
        retired = module.retire(root, workspace, "interrupted")
        self.assertTrue(retired["retired"])
        self.assertEqual(retired["disposition"], "interrupted")
        self.assertEqual((workspace_path / "src/x.py").read_bytes(), b"partial\n")
        with self.assertRaises(CheckError) as closed:
            module.freeze(root, workspace)
        self.assertEqual(closed.exception.code, "workspace_retired")
        with self.assertRaises(CheckError) as closed:
            module.integrate(root, snapshot, self.scope(), "implementer", base_oid)
        self.assertEqual(closed.exception.code, "workspace_retired")

    def test_p1_v009_out_of_scope_snapshot_is_wholly_refused(self):
        module = self.require_snapshot_module()
        root, target_ref, base_oid, workspace, workspace_path = self.prepared(module, "attempt-scope")
        self.write(workspace_path, "src/x.py", b"v1\n")
        self.write(workspace_path, "src/shell.py", b"shell\n")
        snapshot = module.freeze(root, workspace)["snapshot"]
        approved = self.scope()
        validation = module.validate_scope(root, snapshot, approved, "implementer")
        self.assertEqual(validation["disposition"], "rejected_out_of_scope")
        self.assertEqual(validation["reasons"], [{"path": "src/shell.py", "code": "outside_scope"}])
        wrong_role = module.validate_scope(root, snapshot, approved, "tester")
        self.assertEqual(wrong_role["disposition"], "rejected_out_of_scope")
        self.assertTrue(wrong_role["reasons"])
        refused = module.integrate(root, snapshot, approved, "implementer", base_oid)
        self.assertEqual(refused["disposition"], "rejected_out_of_scope")
        self.assertEqual(refused["oid"], snapshot["oid"])
        self.assertEqual(refused["base_oid"], base_oid)
        self.assertEqual(refused["target_oid"], base_oid)
        self.assertEqual(self.git(root, "rev-parse", target_ref), base_oid)
        self.assertEqual((root / "src/x.py").read_bytes(), b"base\n")
        self.assertFalse((root / "src/shell.py").exists())
        self.assertTrue(module.retire(root, workspace, "rejected")["retired"])

    def test_p1_v009_unrelated_dirty_target_is_preserved_through_provision_and_integrate(self):
        module = self.require_snapshot_module()
        root, target_ref, base_oid = self.repository()
        self.write(root, ".omp/config.yml", b"base config\n")
        self.git(root, "add", ".omp/config.yml")
        self.git(root, "commit", "-qm", "config")
        base_oid = self.git(root, "rev-parse", "HEAD")
        self.write(root, ".omp/config.yml", b"dirty local config\n")
        workspace = module.provision(root, "attempt-unrelated-dirt", target_ref, base_oid,
                                     allowed_paths=["src/x.py"])["workspace"]
        workspace_path = Path(workspace["path"])
        snapshot = self.frozen(module, root, workspace, workspace_path)
        integrated = module.integrate(root, snapshot, self.scope(), "implementer", base_oid)
        self.assertEqual(integrated["disposition"], "integrated")
        self.assertEqual((root / "src/x.py").read_bytes(), b"v1\n")
        self.assertEqual((root / ".omp/config.yml").read_bytes(), b"dirty local config\n")

    def test_p1_v009_approved_plan_publication_provisions_and_rejects_changed_bytes(self):
        module = self.require_snapshot_module()
        root, target_ref, base_oid = self.repository()
        plan_path = ".agents/plans/p1/plan.md"
        self.write(root, ".omp/config.yml", b"base config\n")
        self.git(root, "add", ".omp/config.yml")
        self.git(root, "commit", "-qm", "config")
        base_oid = self.git(root, "rev-parse", "HEAD")
        approved_bytes = b"approved plan\n"
        self.write(root, plan_path, approved_bytes)
        self.write(root, ".omp/config.yml", b"dirty local config\n")
        approved = [{"path": plan_path, "sha256": hashlib.sha256(approved_bytes).hexdigest()}]
        self.write(root, plan_path, b"changed plan\n")
        with self.assertRaises(CheckError) as changed:
            module.publish_plan(root, target_ref, base_oid, approved)
        self.assertEqual(changed.exception.code, "plan_artifact_changed")
        self.assertEqual(self.git(root, "rev-parse", target_ref), base_oid)
        self.write(root, plan_path, approved_bytes)
        published = module.publish_plan(root, target_ref, base_oid, approved)
        self.assertEqual(published["disposition"], "published")
        self.assertNotEqual(published["oid"], base_oid)
        self.assertEqual(self.git(root, "rev-parse", target_ref), published["oid"])
        self.assertEqual((root / ".omp/config.yml").read_bytes(), b"dirty local config\n")
        self.assertEqual((root / plan_path).read_bytes(), approved_bytes)
        replayed = module.publish_plan(root, target_ref, base_oid, approved)
        self.assertEqual(replayed["disposition"], "already_published")
        self.assertEqual(replayed["oid"], published["oid"])
        workspace = module.provision(root, "attempt-approved-plan", target_ref, published["oid"],
                                     allowed_paths=["src/x.py"], approved_plan_artifacts=approved)["workspace"]
        workspace_path = Path(workspace["path"])
        snapshot = self.frozen(module, root, workspace, workspace_path)
        self.assertEqual(module.integrate(root, snapshot, self.scope(), "implementer",
                                          published["oid"])["disposition"], "integrated")
        self.assertEqual((root / plan_path).read_bytes(), approved_bytes)
        self.assertEqual((root / ".omp/config.yml").read_bytes(), b"dirty local config\n")
        self.assertEqual((root / "src/x.py").read_bytes(), b"v1\n")
        self.write(root, plan_path, b"later changed plan\n")
        with self.assertRaises(CheckError) as refused:
            module.provision(root, "attempt-changed-plan", target_ref,
                             self.git(root, "rev-parse", target_ref),
                             allowed_paths=["src/x.py"], approved_plan_artifacts=approved)
        self.assertEqual(refused.exception.code, "plan_artifact_changed")

    def test_p1_v009_drift_and_dirty_target_require_recheck_without_overwrite(self):
        module = self.require_snapshot_module()
        root, target_ref, base_oid, workspace, workspace_path = self.prepared(module, "attempt-drift")
        snapshot = self.frozen(module, root, workspace, workspace_path)
        approved = self.scope()
        self.assertEqual(module.validate_scope(root, snapshot, approved, "implementer")["disposition"], "approved")
        self.write(root, "src/d.py", b"d\n")
        self.git(root, "add", "src/d.py")
        self.git(root, "commit", "-qm", "target moved")
        moved_oid = self.git(root, "rev-parse", target_ref)
        self.assertNotEqual(moved_oid, base_oid)
        drifted = module.integrate(root, snapshot, approved, "implementer", base_oid)
        self.assertEqual(drifted["disposition"], "drift_requires_recheck")
        self.assertEqual(drifted["target_oid"], moved_oid)
        self.assertEqual(self.git(root, "rev-parse", target_ref), moved_oid)
        self.assertEqual((root / "src/x.py").read_bytes(), b"base\n")
        self.assertEqual((root / "src/d.py").read_bytes(), b"d\n")

        dirty_root, dirty_ref, dirty_base, dirty_workspace, dirty_path = self.prepared(module, "attempt-dirty")
        dirty_snapshot = self.frozen(module, dirty_root, dirty_workspace, dirty_path)
        self.assertEqual(module.validate_scope(dirty_root, dirty_snapshot, approved, "implementer")["disposition"], "approved")
        # A dirty target on the snapshot delta path is an overlap and requires recheck.
        self.write(dirty_root, "src/x.py", b"dirty\n")
        dirty = module.integrate(dirty_root, dirty_snapshot, approved, "implementer", dirty_base)
        self.assertEqual(dirty["disposition"], "drift_requires_recheck")
        self.assertEqual(dirty["target_oid"], dirty_base)
        self.assertEqual((dirty_root / "src/x.py").read_bytes(), b"dirty\n")
        self.write(dirty_root, ".omp/config.yml", b"unrelated dirty config\n")
        unrelated = module.integrate(dirty_root, dirty_snapshot, approved, "implementer", dirty_base)
        self.assertEqual(unrelated["disposition"], "drift_requires_recheck")
        self.assertEqual((dirty_root / ".omp/config.yml").read_bytes(), b"unrelated dirty config\n")

    def test_p1_v009_approved_plan_artifact_manifest_covers_exact_declared_artifacts(self):
        from test_runtime_state_publication import require_operations_module
        operations = require_operations_module(self)
        module = self.require_snapshot_module()
        plan_ref = ".agents/plans/b07/implementation.md"
        declared = {
            "implementation_plan": plan_ref,
            "spec": ".agents/plans/b07/spec.md",
            "tasks": ".agents/plans/b07/tasks.md",
            "verification_plan": ".agents/plans/b07/verification_plan.md",
        }
        plan = {"plan_ref": plan_ref, "plan_digest": "a" * 64}
        base_state = {"workflow_id": "wf-demo", "artifacts": declared,
                      "approval": {"status": "approved"}}
        with self.assertRaises(operations.OperationError) as missing:
            operations.approved_artifacts(base_state, plan)
        self.assertEqual(missing.exception.code, "invalid_plan_artifacts")
        self.assertEqual(missing.exception.details,
                         {"missing_paths": sorted(declared.values()), "extra_paths": []})
        partial = [{"path": declared[slot], "sha256": f"{index + 1:064x}"}
                   for index, slot in enumerate(("implementation_plan", "spec", "tasks"))]
        partial_state = {**base_state,
                         "approval": {"status": "approved", "approved_plan_artifacts": partial}}
        with self.assertRaises(operations.OperationError) as incomplete:
            operations.approved_artifacts(partial_state, plan)
        self.assertEqual(incomplete.exception.code, "invalid_plan_artifacts")
        self.assertEqual(incomplete.exception.details,
                         {"missing_paths": [declared["verification_plan"]], "extra_paths": []})
        single = {"workflow_id": "wf-demo", "artifacts": {"implementation_plan": plan_ref},
                  "approval": {"status": "approved"}}
        self.assertEqual(operations.approved_artifacts(single, plan),
                         [{"path": plan_ref, "sha256": "a" * 64}])
        root, target_ref, base_oid = self.repository()
        payloads = {path: f"content {slot}\n".encode()
                    for slot, path in declared.items()}
        complete = []
        for slot, path in declared.items():
            self.write(root, path, payloads[path])
            complete.append({"path": path,
                             "sha256": hashlib.sha256(payloads[path]).hexdigest()})
        complete_state = {**base_state,
                          "approval": {"status": "approved", "approved_plan_artifacts": complete}}
        exact_plan = {"plan_ref": plan_ref, "plan_digest": complete[0]["sha256"]}
        self.assertEqual(operations.approved_artifacts(complete_state, exact_plan), complete)
        with self.assertRaises(operations.OperationError) as changed:
            operations.approved_artifacts(complete_state, plan)
        self.assertEqual(changed.exception.code, "plan_artifact_changed")
        published = module.publish_plan(root, target_ref, base_oid, complete)
        self.assertEqual(published["disposition"], "published")
        workspace = module.provision(root, "attempt-four-plan-artifacts", target_ref,
                                     published["oid"], allowed_paths=["src/x.py"],
                                     approved_plan_artifacts=complete)["workspace"]
        workspace_path = Path(workspace["path"])
        for path, payload in payloads.items():
            self.assertEqual((workspace_path / path).read_bytes(), payload)
            committed = subprocess.run(["git", "cat-file", "blob",
                                        f"{published['oid']}:{path}"],
                                       cwd=root, capture_output=True, check=True).stdout
            self.assertEqual(committed, payload)

    def test_p1_v009_autocrlf_plan_and_worker_bytes_are_exact(self):
        module = self.require_snapshot_module()
        for label, plan_bytes in (("lf", b"plan line one\nplan line two\n"),
                                  ("crlf", b"plan line one\r\nplan line two\r\n")):
            with self.subTest(plan_eol=label):
                root, target_ref, base_oid = self.repository()
                self.git(root, "config", "core.autocrlf", "true")
                attributes = root / ".git" / "info" / "attributes"
                attributes.parent.mkdir(parents=True, exist_ok=True)
                attributes.write_text("*.py text eol=lf\n", encoding="utf-8")
                self.assertFalse((root / ".gitattributes").exists())
                plan_path = f".agents/plans/{label}/plan.md"
                self.write(root, plan_path, plan_bytes)
                approved = [{"path": plan_path,
                             "sha256": hashlib.sha256(plan_bytes).hexdigest()}]
                published = module.publish_plan(root, target_ref, base_oid, approved)
                self.assertEqual(published["disposition"], "published")
                workspace = module.provision(
                    root, f"attempt-autocrlf-plan-{label}", target_ref, published["oid"],
                    allowed_paths=["src/x.py"], approved_plan_artifacts=approved)["workspace"]
                workspace_path = Path(workspace["path"])
                self.assertEqual((workspace_path / plan_path).read_bytes(), plan_bytes)
                worker_bytes = b"worker one\r\nworker two\r\n"
                self.write(workspace_path, "src/x.py", worker_bytes)
                snapshot = module.freeze(root, workspace)["snapshot"]
                integrated = module.integrate(root, snapshot, self.scope(), "implementer",
                                              published["oid"])
                self.assertEqual(integrated["disposition"], "integrated")
                blob = subprocess.run(
                    ["git", "cat-file", "blob", f"{snapshot['oid']}:src/x.py"],
                    cwd=root, capture_output=True, check=True).stdout
                self.assertEqual(blob, worker_bytes,
                                 "frozen worker blob must retain exact raw supplied bytes")
                plan_blob = subprocess.run(
                    ["git", "cat-file", "blob", f"{snapshot['oid']}:{plan_path}"],
                    cwd=root, capture_output=True, check=True).stdout
                self.assertEqual(plan_blob, plan_bytes,
                                 "frozen plan blob must retain exact approved bytes")
                with tempfile.TemporaryDirectory() as scratch:
                    subprocess.run(
                        ["git", "checkout-index", f"--prefix={scratch}/", "--", "src/x.py"],
                        cwd=root, check=True, capture_output=True)
                    restore_oracle = (Path(scratch) / "src/x.py").read_bytes()
                self.assertEqual((root / "src/x.py").read_bytes(), restore_oracle,
                                 "delta target must follow normal Git restore configuration")
                self.assertEqual((root / plan_path).read_bytes(), plan_bytes,
                                 "approved plan artifact outside the delta must remain byte-exact")

    def _autocrlf_repository(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        root = Path(temporary.name).resolve()
        self.git(root, "init", "-q")
        self.git(root, "config", "user.name", "Fixture")
        self.git(root, "config", "user.email", "fixture@example.invalid")
        self.git(root, "config", "core.autocrlf", "true")
        self.git(root, "config", "commit.gpgsign", "false")
        branch = self.git(root, "symbolic-ref", "--short", "HEAD")
        target_ref = f"refs/heads/{branch}"
        self.write(root, "src/x.py", b"base\n")
        self.git(root, "add", "src/x.py")
        self.git(root, "commit", "-qm", "base")
        base_oid = self.git(root, "rev-parse", "HEAD")
        (root / "src/x.py").unlink()
        self.git(root, "checkout", "--", "src/x.py")
        return root, target_ref, base_oid

    def test_p1_v009_autocrlf_clean_checkout_is_not_dirty_but_real_edit_is(self):
        module = self.require_snapshot_module()
        root, target_ref, base_oid = self._autocrlf_repository()
        self.assertEqual((root / "src/x.py").read_bytes(), b"base\r\n")
        self.assertEqual(self.git(root, "status", "--porcelain"), "")
        self.assertEqual(self.git(root, "show", f"{base_oid}:src/x.py").encode(),
                         b"base")
        workspace = module.provision(root, "attempt-autocrlf-clean", target_ref, base_oid,
                                     allowed_paths=["src/x.py"])["workspace"]
        workspace_path = Path(workspace["path"])
        self.write(workspace_path, "src/x.py", b"v1\n")
        snapshot = module.freeze(root, workspace)["snapshot"]
        integrated = module.integrate(root, snapshot, self.scope(), "implementer", base_oid)
        self.assertEqual(integrated["disposition"], "integrated")

        dirty_root, dirty_ref, dirty_base = self._autocrlf_repository()
        self.assertEqual((dirty_root / "src/x.py").read_bytes(), b"base\r\n")
        self.write(dirty_root, "src/x.py", b"real edit\r\n")
        self.assertNotEqual(self.git(dirty_root, "status", "--porcelain"), "")
        with self.assertRaises(CheckError) as dirty:
            module.provision(dirty_root, "attempt-autocrlf-dirty", dirty_ref, dirty_base,
                             allowed_paths=["src/x.py"])
        self.assertEqual(dirty.exception.code, "invalid_baseline")

    def test_p1_v009_lost_ack_reconciles_once_and_never_clobbers_edits(self):
        module = self.require_snapshot_module()
        class LostAcknowledgement(Exception):
            pass

        root, target_ref, base_oid, workspace, workspace_path = self.prepared(module, "attempt-lost")
        snapshot = self.frozen(module, root, workspace, workspace_path)
        approved = self.scope()
        seen = []

        def lose_ack(name, attempt_id):
            seen.append((name, attempt_id))
            if name == "after_ref_cas":
                raise LostAcknowledgement("lost acknowledgement")

        with self.assertRaises(LostAcknowledgement):
            module.integrate(root, snapshot, approved, "implementer", base_oid, on_event=lose_ack)
        self.assertIn(("before_ref_cas", "attempt-lost"), seen)
        self.assertIn(("after_ref_cas", "attempt-lost"), seen)
        self.assertEqual(self.git(root, "rev-parse", target_ref), snapshot["oid"])
        reconciled = module.integrate(root, snapshot, approved, "implementer", base_oid)
        self.assertEqual(reconciled["disposition"], "already_integrated")
        self.assertEqual(reconciled["oid"], snapshot["oid"])
        self.assertEqual(reconciled["target_oid"], snapshot["oid"])
        self.assertEqual((root / "src/x.py").read_bytes(), b"v1\n")
        self.assertEqual(self.git(root, "rev-list", "--count", target_ref), "2")

        conflict_root, conflict_ref, conflict_base, conflict_workspace, conflict_path = self.prepared(
            module, "attempt-lost-conflict")
        conflict_snapshot = self.frozen(module, conflict_root, conflict_workspace, conflict_path)
        self.assertEqual(module.validate_scope(conflict_root, conflict_snapshot, approved, "implementer")["disposition"], "approved")
        with self.assertRaises(LostAcknowledgement):
            module.integrate(conflict_root, conflict_snapshot, approved, "implementer", conflict_base,
                             on_event=lose_ack)
        self.assertEqual(self.git(conflict_root, "rev-parse", conflict_ref), conflict_snapshot["oid"])
        self.write(conflict_root, "src/x.py", b"user edit\n")
        with self.assertRaises(CheckError) as pending:
            module.integrate(conflict_root, conflict_snapshot, approved, "implementer", conflict_base)
        self.assertEqual(pending.exception.code, "integration_pending")
        self.assertEqual((conflict_root / "src/x.py").read_bytes(), b"user edit\n")
        self.assertEqual(self.git(conflict_root, "rev-parse", conflict_ref), conflict_snapshot["oid"])
        self.assertEqual(self.git(conflict_root, "rev-list", "--count", conflict_ref), "2")


if __name__ == "__main__":
    unittest.main()
