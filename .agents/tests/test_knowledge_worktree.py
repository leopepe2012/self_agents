"""Legacy worktree-lease identity reader, per-record CAS and ordinary acceptance identity regression."""
import hashlib
import json
import shutil
import stat
import subprocess
import sys
import tempfile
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

    def test_identity_is_exact_and_stale_state_publish_is_rejected(self):
        self.assertEqual(lease.identity("w1", self.first),
                         {"contract": "knowledge-core-worktree-lease/v1", "workflow_id": "w1", "boundary": self.first})
        with self.assertRaises(CheckError):
            lease.identity("w1", self.second)
        for retired in ("acquire", "release", "require_owner", "require_free"):
            self.assertFalse(hasattr(lease, retired), retired)
        ref = ".agents/orchestration/runtime/w1.json"
        state = {"execution": {"project_knowledge": {}}, "current_state": "IMPLEMENTATION"}
        raw = canonical_bytes(state)
        (self.root / ref).write_bytes(raw)
        def candidate(root, value):
            return value["execution"]["project_knowledge"], "w1"
        armed = {"outstanding_boundary": self.first}
        with patch.object(activation, "candidate", side_effect=candidate), \
                patch.object(activation, "pointer"), \
                patch.object(activation, "arm", return_value={"project_knowledge": armed}):
            out = activation.publish_update(self.root, ref, digest_bytes(raw), "arm", {"boundary": self.first})
            published = (self.root / ref).read_bytes()
            with self.assertRaises(CheckError):
                activation.publish_update(self.root, ref, digest_bytes(raw), "arm", {"boundary": self.first})
            self.assertEqual((self.root / ref).read_bytes(), published)
        self.assertEqual(digest_bytes((self.root / ref).read_bytes()), out["state_sha256"])
        # A publication neither creates nor requires a worktree-wide lease.
        self.assertFalse((self.root / lease.REF).exists())


@unittest.skipUnless(default_live_enabled(), "Harness occupant tests require active v6")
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
        identity = lease.identity_pointer(self.root, workflow)
        lease.enroll(self.root, workflow, identity)
        state = {"workflow_id": workflow, "current_state": "COMPLETED",
                 "workflow_definition_version": 6, "workflow_name": "wf_feature_development",
                 "execution": {"project_knowledge": {"contract_profile": "knowledge-core/harness-v1",
                                                     "worktree_identity": identity}}}
        (self.runtime / (workflow + ".json")).write_bytes(canonical_bytes(state))
        return state

    def save_binding(self, workflow):
        ref = f".agents/orchestration/runtime/{workflow}-evidence/core-session-binding.json"
        path = self.root / ref
        path.write_bytes(canonical_bytes({"contract": "knowledge-core-session-binding/v1",
            "workflow_id": workflow, "state_ref": f".agents/orchestration/runtime/{workflow}.json",
            "workspace": str(self.root.resolve()), "session_sha256": "a"*64}))
        return path

    def save_diagnostic(self, workflow, diagnostic):
        ref = f".agents/orchestration/runtime/{workflow}-evidence/binding-recovery.json"
        raw = canonical_bytes(diagnostic)
        (self.root / ref).write_bytes(raw)
        return {"diagnostic": {"ref": ref, "sha256": digest_bytes(raw)}}

    def test_foreign_occupant_refused_after_terminal_cleanup_crash(self):
        from knowledge_recovery_control import retained_binding, recover_binding
        first = self.state_for("w1")
        first_pin = lease.expected_occupant(self.root, first)
        binding = self.save_binding("w1")
        before = binding.read_bytes()
        ref = ".agents/orchestration/runtime/w1.json"
        expected = digest_bytes((self.root / ref).read_bytes())
        with patch("knowledge_recovery_control.historical"):
            diagnostic = retained_binding(self.root, first, {})["diagnostic"]
            request = self.save_diagnostic("w1", diagnostic)
            # Simulate the crash after occupant unlink but before binding unlink.
            lease.remove_occupant(self.root, first_pin)
            second = self.state_for("w2")
            second_pin = lease.expected_occupant(self.root, second)
            with self.assertRaisesRegex(CheckError, "occupant replaced"):
                retained_binding(self.root, first, {})
            with self.assertRaisesRegex(CheckError, "occupant replaced"):
                recover_binding(self.root, ref, expected, request)
            self.assertEqual(binding.read_bytes(), before)
            self.assertEqual(lease.occupant_pointer(self.root), second_pin)

            # A retained diagnostic naming the successor is not cleanup authority,
            # even after the original binding has disappeared.
            binding.unlink()
            request = self.save_diagnostic("w1", {**diagnostic, "occupant": second_pin})
            with self.assertRaisesRegex(CheckError, "does not identify"):
                recover_binding(self.root, ref, expected, request)
            self.assertEqual(lease.occupant_pointer(self.root), second_pin)

    def test_exact_binding_recovery_is_idempotent(self):
        from knowledge_recovery_control import retained_binding, recover_binding
        state = self.state_for("w1")
        binding = self.save_binding("w1")
        ref = ".agents/orchestration/runtime/w1.json"
        expected = digest_bytes((self.root / ref).read_bytes())
        with patch("knowledge_recovery_control.historical"):
            request = self.save_diagnostic("w1", retained_binding(self.root, state, {})["diagnostic"])
            self.assertEqual(recover_binding(self.root, ref, expected, request)["outcome"], "binding_recovered")
            self.assertFalse(binding.exists())
            self.assertIsNone(lease.occupant_pointer(self.root))
            self.assertEqual(recover_binding(self.root, ref, expected, request)["outcome"], "binding_already_recovered")

    def test_retained_cancellation_refuses_same_worktree_successor_after_release(self):
        state = self.state_for("w1")
        original_pin = lease.expected_occupant(self.root, state)
        resolution_ref = ".agents/orchestration/runtime/w1-evidence/retained-resolution.json"
        raw = canonical_bytes({"outcome": "interrupted",
                               "retained_disposition": {"ref": "retained.json", "sha256": "a"*64}})
        (self.root / resolution_ref).write_bytes(raw)
        state["current_state"] = "CANCELLED"
        state["status"] = "cancelled"
        state["execution"]["project_knowledge"]["boundary_history"] = [
            {"ref": resolution_ref, "sha256": digest_bytes(raw)}]
        state_path = self.runtime / "w1.json"
        state_path.write_bytes(canonical_bytes(state))
        before = state_path.read_bytes()
        lease.remove_occupant(self.root, original_pin)
        self.assertIsNone(lease.occupant_pointer(self.root))
        with self.assertRaisesRegex(CheckError, "Worktree quarantined by retained cancellation"):
            lease.enroll(self.root, "w2", lease.identity_pointer(self.root, "w2"))
        self.assertEqual(state_path.read_bytes(), before)
        self.assertEqual((self.root / resolution_ref).read_bytes(), raw)
        self.assertIsNone(lease.occupant_pointer(self.root))
        self.assertFalse((self.runtime / "w2-evidence").exists())

    def test_vp038_competing_process_cannot_take_held_occupant_guard(self):
        import sys
        from runtime_state_publication import publication_guard
        state = self.state_for("w1")
        pin = lease.expected_occupant(self.root, state)
        scripts = str(Path(lease.__file__).parent)
        code = """
import sys
from pathlib import Path
sys.path.insert(0, sys.argv[1])
from knowledge_worktree import enroll, identity_pointer
root = Path(sys.argv[2])
try:
    enroll(root, "w2", identity_pointer(root, "w2"))
except FileExistsError:
    sys.exit(73)
sys.exit(0)
"""
        with publication_guard(self.root / lease.OCCUPANT):
            proc = subprocess.run([sys.executable, "-c", code, scripts, str(self.root)],
                                  capture_output=True, text=True, timeout=30)
            self.assertEqual(proc.returncode, 73, proc.stdout + proc.stderr)
            self.assertEqual(lease.occupant_pointer(self.root), pin)
        self.assertTrue(lease.remove_occupant(self.root, pin))
        proc = subprocess.run([sys.executable, "-c", code, scripts, str(self.root)],
                              capture_output=True, text=True, timeout=30)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertEqual(lease.occupant_pointer(self.root)["sha256"],
                         digest_bytes(lease.occupant_bytes("w2", lease.identity_pointer(self.root, "w2"))))

    def test_shared_guard_excludes_enrollment_and_cleanup(self):
        from runtime_state_publication import publication_guard
        state = self.state_for("w1")
        pin = lease.expected_occupant(self.root, state)
        with publication_guard(self.root / lease.OCCUPANT):
            with self.assertRaises(FileExistsError):
                lease.remove_occupant(self.root, pin)
            with self.assertRaises(FileExistsError):
                lease.enroll(self.root, "w2", lease.identity_pointer(self.root, "w2"))
        self.assertEqual(lease.occupant_pointer(self.root), pin)
        self.assertTrue(lease.remove_occupant(self.root, pin))
        self.assertFalse(lease.remove_occupant(self.root, pin))
        second = self.state_for("w2")
        with self.assertRaisesRegex(CheckError, "occupant replaced"):
            lease.remove_occupant(self.root, pin)
        self.assertEqual(lease.occupant_pointer(self.root), lease.expected_occupant(self.root, second))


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
import contextlib, json, sys
from pathlib import Path
sys.path.insert(0, sys.argv[1])
import runtime_state_publication as publication

root, workflow, expected, token, role = (Path(sys.argv[2]), sys.argv[3], sys.argv[4],
                                        sys.argv[5], sys.argv[6])
real_guard = publication.publication_guard
gated = {"done": False}
pending = {}

@contextlib.contextmanager
def contender_guard(target, **kwargs):
    # Hold the contender before guard acquisition, then release on the parent's pipe event.
    if not gated["done"]:
        gated["done"] = True
        print("ready", file=sys.stderr, flush=True)
        sys.stdin.readline()
    for path, raw in pending.items():
        path.write_bytes(raw)
    pending.clear()
    with real_guard(target, **kwargs):
        print("guard-acquired", file=sys.stderr, flush=True)
        yield

publication.publication_guard = contender_guard
try:
    if role == "abandon":
        import argparse, tester_stage
        raise SystemExit(tester_stage.abandon_stage(argparse.Namespace(
            root=str(root), workflow_id=workflow, cycle_token=token,
            expected_state_sha256=expected)))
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
    publish_update(root, ref, expected, "arm", request)
    print(json.dumps({"armed": True}))
except SystemExit:
    raise
except Exception as exc:
    print(json.dumps({"armed": False, "error": str(exc), "error_type": type(exc).__name__}))
    raise SystemExit(2)
"""


@unittest.skipUnless(default_live_enabled(), "F retirement races require active v6")
class CrossProcessRetirementTests(unittest.TestCase):
    """AC-001/002/003/007: the shared publication guard serializes F retirement.

    The fixture is a genuinely bootstrapped F delivery captured immediately
    after an unused PRE open. Real subprocesses contend for the same guard and
    state CAS; no sleep-based ordering is used.
    """

    @classmethod
    def setUpClass(cls):
        from test_knowledge_candidate_integration import core_lifecycle_captures
        cls.capture = core_lifecycle_captures(flex=True)["flex_pre_open_pre_implement_testing"]

    def setUp(self):
        from test_knowledge_candidate_integration import remove_git_dir
        from test_check_knowledge_targets import WORKFLOW_ID
        self.root = Path(tempfile.mkdtemp(prefix="flex-retirement-race-")).resolve()
        self.addCleanup(remove_git_dir, self.root)
        shutil.copytree(self.capture, self.root, dirs_exist_ok=True)
        self.workflow = WORKFLOW_ID
        self.state_path = self.root / f".agents/orchestration/runtime/{self.workflow}.json"
        binding = self.root / ".agents/orchestration/runtime/.knowledge-core-session-binding.json"
        record = json.loads(binding.read_text(encoding="utf-8"))
        record["workspace"] = str(self.root.resolve())
        binding.write_text(json.dumps(record), encoding="utf-8")
        opened = subprocess.run([sys.executable, str(SCRIPTS / "tester_stage.py"), "open",
                                 "--root", str(self.root), "--workflow-id", self.workflow,
                                 "--now", "2026-10-24T12:00:00+00:00",
                                 "--case-id", "VP-001", "--requirement-id", "REQ-001"],
                                capture_output=True, text=True, encoding="utf-8", timeout=120)
        self.assertEqual(opened.returncode, 0, opened.stdout + opened.stderr)
        state = json.loads(self.state_path.read_text(encoding="utf-8"))
        self.token = state["execution"]["dispatch_return"]["cycle_token"]
        self.sha = hashlib.sha256(self.state_path.read_bytes()).hexdigest()

    def abandon_command(self, token, sha):
        return [sys.executable, str(SCRIPTS / "tester_stage.py"), "abandon",
                "--root", str(self.root), "--workflow-id", self.workflow,
                "--cycle-token", token, "--expected-state-sha256", sha]

    def abandon(self, token, sha):
        return subprocess.run(self.abandon_command(token, sha), capture_output=True,
                              text=True, encoding="utf-8", timeout=120)

    def knowledge(self):
        return json.loads(self.state_path.read_text(encoding="utf-8"))["execution"]["project_knowledge"]

    def test_held_guard_blocks_marker_publication_and_retirement(self):
        holder = subprocess.Popen([sys.executable, "-c", HOLDER_SCRIPT, str(SCRIPTS), str(self.state_path)],
                                  stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                  text=True, encoding="utf-8")
        request = {"workflow_id": self.workflow, "state_sha256": self.sha, "owner": "a" * 64,
                   "operation": "lifecycle", "value": {}, "raw": "{}"}
        try:
            self.assertEqual(holder.stdout.readline().strip(), "held")
            with self.assertRaises(FileExistsError):
                lease.publish_flex_native(self.root, request)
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
        # Released: the same publication reaches its own authority refusal.
        with self.assertRaises(Exception) as caught:
            lease.publish_flex_native(self.root, request)
        self.assertNotIsInstance(caught.exception, FileExistsError)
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
        opened = subprocess.run([sys.executable, str(SCRIPTS / "tester_stage.py"), "open",
                                 "--root", str(self.root), "--workflow-id", self.workflow,
                                 "--now", "2026-10-24T12:00:00+00:00",
                                 "--case-id", "VP-001", "--requirement-id", "REQ-001"],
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

    def contender(self, role):
        process = subprocess.Popen([sys.executable, "-c", CONTENDER_SCRIPT, str(SCRIPTS),
                                    str(self.root), self.workflow, self.sha, self.token, role],
                                   stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                   stderr=subprocess.PIPE, text=True, encoding="utf-8")
        self.assertEqual(process.stderr.readline().strip(), "ready")
        return process

    @staticmethod
    def release(process):
        process.stdin.write("go\n")
        process.stdin.flush()
        return process.communicate(timeout=180)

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
        self.assertEqual(json.loads(armed[0])["error_type"], "StateConflictError")
        self.assertIn("Stale runtime state; reload before publication", json.loads(armed[0])["error"])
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


if __name__ == "__main__":
    unittest.main()
