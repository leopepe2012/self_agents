"""B01 staged bootstrap: real CLI, temporary files, no installed runner claims."""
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

ROOT = Path(__file__).resolve().parents[2]
SCRIPTS = ROOT / ".agents/scripts"
sys.path.insert(0, str(SCRIPTS))
from knowledge_bootstrap import canonical_bytes, fragment, propose
from workflow_definition import definition_error, default_live_enabled
from check_knowledge_targets import CheckError
from knowledge_operations import _scaffold_authority


def publish(root, ref, expected):
    from knowledge_bootstrap import publish as _impl
    with _scaffold_authority(Path(root).resolve()):
        return _impl(root, ref, expected)


def publish_checked(root, ref, expected):
    from knowledge_bootstrap import publish_checked as _impl
    with _scaffold_authority(Path(root).resolve()):
        return _impl(root, ref, expected)


def transition_publish(root, ref, expected, request, **kwargs):
    from knowledge_transition import publish as _impl
    with _scaffold_authority(Path(root).resolve()):
        return _impl(root, ref, expected, request, **kwargs)


class BootstrapTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        # Publication requires a Git checkout whose runtime evidence is ignored.
        subprocess.run(["git", "init", "-q", str(self.root)], check=True)
        (self.root / ".git/info/exclude").write_text(".agents/orchestration/runtime/\n", encoding="utf-8")
        (self.root / "anchor.txt").write_text("fixture\n", encoding="utf-8")
        subprocess.run(["git", "-C", str(self.root), "add", "anchor.txt"], check=True)
        subprocess.run(["git", "-C", str(self.root), "-c", "user.name=Fixture", "-c", "user.email=fixture@example.invalid",
                        "commit", "-qm", "fixture"], check=True)
        shutil.copytree(ROOT / ".agents/orchestration", self.root / ".agents/orchestration",
                        ignore=shutil.ignore_patterns("runtime"))
        self.ref = ".agents/orchestration/runtime/fixture.json"
        self.path = self.root / self.ref
        self.path.parent.mkdir()
        self.state = self.template("wf_feature_development")
        self.persist()

    def template(self, name):
        text = (self.root / ".agents/orchestration" / name / "state-model.md").read_text(encoding="utf-8")
        state = json.loads(re.search(r"## Runtime state template[\s\S]*?\x60\x60\x60json\n([\s\S]*?)\n\x60\x60\x60", text)[1])
        state.update(workflow_id="fixture", workflow_definition_version=6)
        state["metadata"]["updated_at"] = "2026-11-25T00:00:00Z"
        return state

    def persist(self):
        self.path.write_bytes(canonical_bytes(self.state))

    def digest(self):
        return hashlib.sha256(self.path.read_bytes()).hexdigest()

    def cli(self, phase):
        result = subprocess.run([sys.executable, str(SCRIPTS / "knowledge_runtime.py"), "--root",
                                 str(self.root), "--state", self.ref, "--phase", phase],
                                capture_output=True, text=True, encoding="utf-8")
        return result.returncode, json.loads(result.stdout)

    def test_all_delivery_bootstrap_read_only(self):
        import inspect
        # PRE-O-001 / VP-001: no legacy profile registration remains; fresh v6 pins no profile.
        self.assertNotIn("profile", inspect.signature(fragment).parameters)
        for name in ("wf_feature_development", "wf_bug_resolving", "wf_quick_update"):
            with self.subTest(name=name):
                self.state = self.template(name)
                self.persist()
                before = self.digest()
                code, out = self.cli("bootstrap")
                self.assertEqual(code, 0, out)
                self.assertEqual(out["policy_snapshot"]["policy_mode"], "auto")
                self.assertEqual(out["policy_snapshot"]["initial_registry_status"], "missing")
                self.assertEqual(hashlib.sha256(out["policy_bytes"].encode()).hexdigest(),
                                 out["project_knowledge"]["policy"]["sha256"])
                self.assertFalse(out["transition_authorized"])
                self.assertFalse({"contract_profile", "retry_policy", "retry_policy_ref", "worktree_identity"}
                                 & set(out["project_knowledge"]))
                self.assertEqual(before, self.digest())
                self.assertFalse((self.root / ".agents/domain/index.md").exists())
                self.assertFalse((self.root / out["project_knowledge"]["policy"]["ref"]).exists())
                self.assertNotEqual(self.cli("plan")[0], 0)

    def test_independent_initial_advisor_opt_in_is_preserved(self):
        self.state["execution"]["advisor_reconciliation"]={
            "mode":"checkpoint","ledger_ref":".agents/orchestration/runtime/fixture-evidence/advisor-concerns.json"}
        self.persist()
        result=publish(self.root,self.ref,self.digest())
        self.assertEqual(result["outcome"],"ready")
        saved=json.loads(self.path.read_text(encoding="utf-8"))
        self.assertEqual(saved["execution"]["advisor_reconciliation"],self.state["execution"]["advisor_reconciliation"])
        ledger = json.loads((self.root/self.state["execution"]["advisor_reconciliation"]["ledger_ref"]).read_text(encoding="utf-8"))
        self.assertEqual(ledger["contract"], "advisor-reconciliation/v1")
        self.assertEqual(ledger["workflow_id"], "fixture")
        self.assertEqual(ledger["mode"], "checkpoint")

    def test_fresh_advisor_completion_profile_is_pinned_on_bootstrap(self):
        self.state["execution"]["advisor_reconciliation"] = {
            "mode": "checkpoint",
            "ledger_ref": ".agents/orchestration/runtime/fixture-evidence/advisor-concerns.json",
            "completion_profile": "advisor-completion/v1",
        }
        self.persist()
        try:
            result = publish(self.root, self.ref, self.digest())
        except CheckError as exc:
            self.fail("fresh advisor-completion/v1 enrollment was refused: " + str(exc))
        self.assertEqual(result["outcome"], "ready")
        saved = json.loads(self.path.read_text(encoding="utf-8"))
        self.assertEqual(saved["execution"]["advisor_reconciliation"]["completion_profile"],
                         "advisor-completion/v1")
        self.assertTrue((self.root / saved["execution"]["advisor_reconciliation"]["ledger_ref"]).exists())

    def linked_worktree(self, name):
        linked = self.root / name
        subprocess.run(["git", "-C", str(self.root), "worktree", "add", "--detach", str(linked)],
                       check=True, capture_output=True)
        shutil.copytree(ROOT / ".agents/orchestration", linked / ".agents/orchestration",
                        ignore=shutil.ignore_patterns("runtime"))
        return linked

    def bootstrap_in(self, where, workflow_id):
        state = self.template("wf_feature_development")
        state["workflow_id"] = workflow_id
        ref = f".agents/orchestration/runtime/{workflow_id}.json"
        target = where / ref
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(canonical_bytes(state))
        digest = hashlib.sha256(target.read_bytes()).hexdigest()
        return publish(where, ref, digest)

    def test_shared_checkout_primary_and_linked_bootstrap_preserve_other_workflow(self):
        linked = self.linked_worktree("linked-shared")
        for where in (self.root, linked):
            with self.subTest(checkout=where.name):
                first_id, second_id = "first-" + where.name, "second-" + where.name
                try:
                    self.bootstrap_in(where, first_id)
                except CheckError as exc:
                    self.fail("shared primary/linked bootstrap was refused: " + str(exc))
                first = where / f".agents/orchestration/runtime/{first_id}.json"
                before = first.read_bytes()
                dirty = where / "unfinished.txt"
                dirty.write_bytes(b"unfinished operator edit\n")
                try:
                    result = self.bootstrap_in(where, second_id)
                except CheckError as exc:
                    self.fail("second workflow in shared checkout was refused: " + str(exc))
                self.assertEqual(result["outcome"], "ready")
                second_ref = f".agents/orchestration/runtime/{second_id}.json"
                second = where / second_ref
                replay = publish(where, second_ref, hashlib.sha256(second.read_bytes()).hexdigest())
                self.assertEqual(replay["project_knowledge"], result["project_knowledge"])
                self.assertEqual(first.read_bytes(), before)
                self.assertEqual(dirty.read_bytes(), b"unfinished operator edit\n")
                self.assertFalse((where / ".agents/orchestration/runtime/.knowledge-core-worktree-occupant.json").exists())

    def test_shared_checkout_retained_cancelled_workflow_does_not_quarantine_successor(self):
        self.linked_worktree("linked-anchor")
        runtime = self.root / ".agents/orchestration/runtime"
        cancelled = self.template("wf_feature_development")
        cancelled.update(workflow_id="retained", current_state="CANCELLED", status="cancelled", active_agent=None)
        ref = ".agents/orchestration/runtime/retained-evidence/retained-resolution.json"
        resolution = canonical_bytes({"outcome": "interrupted", "retained_disposition": {"ref": "retained.json", "sha256": "a"*64}})
        (self.root / ref).parent.mkdir(parents=True)
        (self.root / ref).write_bytes(resolution)
        cancelled["execution"]["project_knowledge"]["boundary_history"] = [{"ref": ref, "sha256": hashlib.sha256(resolution).hexdigest()}]
        prior = runtime / "retained.json"
        prior.write_bytes(canonical_bytes(cancelled))
        before = prior.read_bytes()
        dirty = self.root / "unfinished.txt"
        dirty.write_bytes(b"keep partial work\n")
        try:
            result = self.bootstrap_in(self.root, "successor")
        except CheckError as exc:
            self.fail("retained cancellation quarantined shared checkout: " + str(exc))
        self.assertEqual(result["outcome"], "ready")
        self.assertEqual(prior.read_bytes(), before)
        self.assertEqual((self.root / ref).read_bytes(), resolution)
        self.assertEqual(dirty.read_bytes(), b"keep partial work\n")

    def test_shared_checkout_hard_process_exit_requires_exact_lock_recovery_before_bootstrap_replay(self):
        from runtime_state_publication import lock_path, guard_path
        for stop_after in ("policy", "state"):
            with self.subTest(stop_after=stop_after):
                linked = self.linked_worktree("crash-" + stop_after)
                ref = ".agents/orchestration/runtime/w1.json"
                target = linked / ref
                target.parent.mkdir(parents=True, exist_ok=True)
                state = self.template("wf_feature_development")
                state["workflow_id"] = "w1"
                target.write_bytes(canonical_bytes(state))
                before = target.read_bytes()
                sha = hashlib.sha256(before).hexdigest()
                # Exit the child without executing finally blocks: both OS
                # guards are released, but the publication record must remain.
                script = """
import os, sys
from pathlib import Path
sys.path.insert(0, sys.argv[1])
import knowledge_bootstrap
original = knowledge_bootstrap._temporary
def stop(parent, raw):
    result = original(parent, raw)
    if ((sys.argv[4] == "policy" and parent.name == "w1-evidence")
            or (sys.argv[4] == "state" and parent.name == "runtime")):
        os._exit(73)
    return result
knowledge_bootstrap._temporary = stop
import knowledge_operations
with knowledge_operations._scaffold_authority(Path(sys.argv[2]).resolve()):
    knowledge_bootstrap.publish(Path(sys.argv[2]), ".agents/orchestration/runtime/w1.json", sys.argv[3])
"""
                run = subprocess.run([sys.executable, "-c", script, str(SCRIPTS), str(linked), sha, stop_after],
                                     capture_output=True, text=True, timeout=30)
                self.assertEqual(run.returncode, 73, run.stdout + run.stderr)
                self.assertEqual(target.read_bytes(), before)
                lock = lock_path(target)
                guard = guard_path(target)
                retained_lock = lock.read_bytes()
                retained_guard = guard.read_bytes()
                evidence = linked / ".agents/orchestration/runtime/w1-evidence"
                evidence.mkdir(exist_ok=True)
                with self.assertRaises(FileExistsError):
                    publish(linked, ref, sha)
                self.assertEqual(lock.read_bytes(), retained_lock)
                def write_request(name, value):
                    path = evidence / name
                    path.write_bytes(canonical_bytes(value))
                    return {"ref": path.relative_to(linked).as_posix(),
                            "sha256": hashlib.sha256(path.read_bytes()).hexdigest()}
                def cli(phase, request, operation=None):
                    args = [sys.executable, str(SCRIPTS / "knowledge_runtime.py"), "--root", str(linked),
                            "--state", ref, "--phase", phase, "--core-request", request["ref"]]
                    if operation:
                        args += ["--publish-operation", operation, "--expected-state-sha256", sha]
                    p = subprocess.run(args, capture_output=True, text=True, timeout=30)
                    self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
                    return json.loads(p.stdout)
                preview = cli("core-recover-lock", write_request("lock-preview.json", {}))
                diagnostic = write_request("lock-diagnostic.json", preview["diagnostic"])
                from test_knowledge_crash_recovery import _submit
                payload = {"diagnostic": diagnostic}
                operation_id = f"w1:cr019-recover-lock-{stop_after}"
                result = _submit(linked, "w1", sha, operation_id, "recover-lock", payload)
                self.assertEqual(result["result"]["outcome"], "publication_lock_recovered")
                self.assertFalse(lock.exists())
                self.assertEqual(guard.read_bytes(), retained_guard)
                recovered_state = json.loads(target.read_bytes())
                before_state = json.loads(before)
                recovered_state.pop("operation_head", None)
                self.assertEqual(recovered_state, before_state)
                self.assertEqual(_submit(linked, "w1", sha, operation_id, "recover-lock", payload), result)
                recovered_sha = hashlib.sha256(target.read_bytes()).hexdigest()
                self.assertEqual(publish(linked, ref, recovered_sha)["outcome"], "ready")
                replay_sha = hashlib.sha256(target.read_bytes()).hexdigest()
                self.assertEqual(publish(linked, ref, replay_sha)["outcome"], "already_initialized")

    def test_shared_checkout_replay_ignores_legacy_checkout_bytes(self):
        linked = self.linked_worktree("linked-replay")
        first = self.bootstrap_in(linked, "w1")
        ref = ".agents/orchestration/runtime/w1.json"
        target = linked / ref
        digest = hashlib.sha256(target.read_bytes()).hexdigest()
        legacy = (
            ".agents/orchestration/runtime/.knowledge-core-worktree-occupant.json",
            ".agents/orchestration/runtime/.knowledge-core-worktree-lease.json",
            ".agents/orchestration/runtime/w1-evidence/core-worktree-identity.json",
        )
        for raw in (None, b"{", b'{"workflow_id":"foreign"}\n'):
            with self.subTest(raw=raw):
                for name in legacy:
                    path = linked / name
                    if raw is None:
                        path.unlink(missing_ok=True)
                    else:
                        path.write_bytes(raw)
                before = target.read_bytes()
                try:
                    replay = publish(linked, ref, digest)
                except CheckError as exc:
                    self.fail("legacy checkout bytes vetoed replay: " + str(exc))
                self.assertEqual(replay["project_knowledge"], first["project_knowledge"])
                self.assertEqual(target.read_bytes(), before)
                for name in legacy:
                    path = linked / name
                    self.assertEqual(path.read_bytes() if path.exists() else None, raw)

    @unittest.skipUnless(default_live_enabled(), "Harness enrollment requires active v6")
    def test_vp010_second_workflow_in_another_linked_worktree_is_admitted(self):
        self.bootstrap_in(self.linked_worktree("linked-a"), "w1")
        self.assertEqual(self.bootstrap_in(self.linked_worktree("linked-b"), "w2")["outcome"], "ready")

    def test_vp010_vp040_bootstrap_is_unprofiled_without_identity_or_occupant(self):
        linked = self.linked_worktree("linked-a")
        result = self.bootstrap_in(linked, "w1")
        knowledge = result["project_knowledge"]
        self.assertNotIn("contract_profile", knowledge)
        self.assertNotIn("worktree_identity", knowledge)
        self.assertFalse((linked / ".agents/orchestration/runtime/.knowledge-core-worktree-occupant.json").exists())


    def test_publish_retry_and_drift(self):
        initial = self.digest()
        result = publish(self.root, self.ref, initial)
        self.assertEqual(result["outcome"], "ready")
        policy = self.root / result["project_knowledge"]["policy"]["ref"]
        original = policy.read_bytes()
        with self.assertRaises(CheckError):
            publish(self.root, self.ref, initial)
        (self.root / ".agents/project-knowledge.json").write_text('{"mode":"disabled"}')
        self.assertEqual(publish(self.root, self.ref, self.digest())["outcome"], "already_initialized")
        self.assertEqual(policy.read_bytes(), original)
        policy.write_bytes(b"{}")
        self.assertNotEqual(self.cli("bootstrap")[0], 0)

    def test_policy_only_partial_publication(self):
        out = propose(self.root, self.ref, self.state)
        p = self.root / out["project_knowledge"]["policy"]["ref"]
        p.parent.mkdir()
        p.write_bytes(out["policy_bytes"].encode())
        self.assertEqual(publish(self.root, self.ref, self.digest())["outcome"], "ready")

    def test_policy_only_conflict(self):
        out = propose(self.root, self.ref, self.state)
        p = self.root / out["project_knowledge"]["policy"]["ref"]
        p.parent.mkdir()
        p.write_bytes(b"{}")
        self.assertNotEqual(self.cli("bootstrap")[0], 0)
        self.assertEqual(p.read_bytes(), b"{}")

    def test_policy_modes_and_invalid(self):
        cfg = self.root / ".agents/project-knowledge.json"
        for mode, expected in (("disabled", "not_inspected"), ("opt_in", "missing")):
            cfg.write_text(json.dumps({"mode": mode}))
            code, out = self.cli("bootstrap")
            self.assertEqual(code, 0, out)
            self.assertEqual(out["policy_snapshot"]["initial_registry_status"], expected)
        cfg.write_text('{"mode":"invalid"}')
        self.assertNotEqual(self.cli("bootstrap")[0], 0)

    def test_refuse_nonfresh_excluded_and_legacy(self):
        self.state["history"] = [{"event": "prior"}]
        self.persist()
        self.assertNotEqual(self.cli("bootstrap")[0], 0)
        self.state = self.template("wf_code_review")
        self.persist()
        self.assertNotEqual(self.cli("bootstrap")[0], 0)
        self.state = self.template("wf_feature_development")
        self.state["workflow_definition_version"] = 5
        self.persist()
        self.assertNotEqual(self.cli("bootstrap")[0], 0)
        self.assertIsNotNone(definition_error(self.state, False, current=6))
        self.assertIsNone(definition_error(self.state, True, current=6))


if __name__ == "__main__":
    unittest.main()
