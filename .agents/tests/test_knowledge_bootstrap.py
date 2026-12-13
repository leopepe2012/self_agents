"""B01 staged bootstrap: real CLI, temporary files, no installed runner claims."""
import hashlib
import json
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
from knowledge_bootstrap import canonical_bytes, fragment, propose, publish
from workflow_definition import definition_error, default_live_enabled
from check_knowledge_targets import CheckError


class BootstrapTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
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
                self.assertEqual(before, self.digest())
                self.assertFalse((self.root / "docs/domain/index.md").exists())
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
        self.assertFalse((self.root/self.state["execution"]["advisor_reconciliation"]["ledger_ref"]).exists())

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

    def test_pinned_profile_fresh_bootstrap_and_no_downgrade(self):
        from unittest.mock import patch
        from workflow_definition import B1_CONTRACT_PROFILE
        with patch("workflow_definition.B1_PROFILE_WRITER_ENABLED",True):
            proposal=publish(self.root,self.ref,self.digest())
        self.assertEqual(proposal["project_knowledge"]["contract_profile"],B1_CONTRACT_PROFILE)
        original=self.path.read_bytes()
        again=publish(self.root,self.ref,self.digest())
        self.assertEqual(again["project_knowledge"]["contract_profile"],B1_CONTRACT_PROFILE)
        self.assertEqual(self.path.read_bytes(),original)

    def test_vp001_flex_profile_creation_and_mixed_identity_refusal(self):
        """AC-006/008: only the exact null-policy F fragment acquires F; all other lanes keep their readers."""
        import workflow_definition as wd
        flex = "knowledge-core/flex-v1"
        try:
            exact = fragment(None, profile=flex)
        except (ValueError, CheckError) as exc:
            self.fail("approved flex null-policy fragment is refused: " + str(exc))
        self.assertEqual(exact["contract_profile"], flex)
        self.assertIsNone(exact["policy"])
        for absent in ("retry_policy", "retry_policy_ref", "worktree_identity"):
            self.assertNotIn(absent, exact)
        self.assertEqual(wd.core_contract_profile(dict(exact)), flex)
        self.assertIsNone(wd.b_family_profile(dict(exact)))
        self.assertFalse(wd.harness_profile(dict(exact)))
        self.assertEqual(wd.plan_check_contract(dict(exact)), "knowledge-plan-check/v2")
        self.assertTrue(wd.profile_history_required(dict(exact)))
        # Retained readers keep their behavior for absent, B1 and Harness identities.
        for profile, b_family in ((None, None), (wd.B1_CONTRACT_PROFILE, wd.B1_CONTRACT_PROFILE),
                                  (wd.HARNESS_CONTRACT_PROFILE, None)):
            with self.subTest(profile=profile):
                knowledge = fragment(None)
                if profile is not None:
                    knowledge["contract_profile"] = profile
                self.assertEqual(wd.core_contract_profile(knowledge), profile)
                self.assertEqual(wd.b_family_profile(knowledge), b_family)
        # Mixed identities stay invalid; F never absorbs B retry fields.
        for mixed in ({**exact, "retry_policy": {}},
                      {**exact, "retry_policy_ref": {"ref": "x", "sha256": "a" * 64}}):
            with self.subTest(mixed=sorted(mixed)):
                with self.assertRaises(ValueError):
                    wd.core_contract_profile(dict(mixed))
        with self.assertRaisesRegex(ValueError, "Unsupported explicit core contract profile"):
            wd.core_contract_profile({"contract_profile": "knowledge-core/unknown"})
        # Fresh creation accepts the exact pristine F fragment and pins the ordinary policy.
        self.state["execution"]["project_knowledge"] = dict(exact)
        self.persist()
        proposal = propose(self.root, self.ref, self.state)
        self.assertEqual(proposal["outcome"], "ready")
        pinned = proposal["project_knowledge"]
        self.assertEqual(pinned["contract_profile"], flex)
        self.assertNotIn("retry_policy", pinned)
        self.assertNotIn("worktree_identity", pinned)
        self.assertIsInstance(pinned["policy"], dict)
        result = publish(self.root, self.ref, self.digest())
        self.assertEqual(result["outcome"], "ready")
        saved = json.loads(self.path.read_text(encoding="utf-8"))["execution"]["project_knowledge"]
        self.assertEqual(saved, result["project_knowledge"])
        replay = publish(self.root, self.ref, self.digest())
        self.assertEqual(replay["outcome"], "already_initialized")
        self.assertEqual(replay["project_knowledge"], result["project_knowledge"])

    def linked_worktree(self, name):
        if not (self.root / ".git").exists():
            subprocess.run(["git", "init", "-q", str(self.root)], check=True)
            (self.root / ".git/info/exclude").write_text(".agents/orchestration/runtime/\n", encoding="utf-8")
            (self.root / "anchor.txt").write_text("fixture\n", encoding="utf-8")
            subprocess.run(["git", "-C", str(self.root), "add", "anchor.txt"], check=True)
            subprocess.run(["git", "-C", str(self.root), "-c", "user.name=Fixture", "-c", "user.email=fixture@example.invalid",
                            "commit", "-qm", "fixture"], check=True)
        linked = self.root / name
        subprocess.run(["git", "-C", str(self.root), "worktree", "add", "--detach", str(linked)],
                       check=True, capture_output=True)
        shutil.copytree(ROOT / ".agents/orchestration", linked / ".agents/orchestration",
                        ignore=shutil.ignore_patterns("runtime"))
        return linked

    def bootstrap_in(self, where, workflow_id, *, enrolled=True):
        from unittest.mock import patch
        import workflow_definition
        self.assertTrue(hasattr(workflow_definition, "HARNESS_ENROLLMENT_ENABLED"),
                        "approved enrollment switch workflow_definition.HARNESS_ENROLLMENT_ENABLED is missing")
        state = self.template("wf_feature_development")
        state["workflow_id"] = workflow_id
        ref = f".agents/orchestration/runtime/{workflow_id}.json"
        target = where / ref
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(canonical_bytes(state))
        digest = hashlib.sha256(target.read_bytes()).hexdigest()
        with patch("workflow_definition.HARNESS_ENROLLMENT_ENABLED", enrolled):
            return publish(where, ref, digest)

    @unittest.skipUnless(default_live_enabled(), "Harness enrollment requires active v6")
    def test_vp010_vp024_linked_bootstrap_pins_harness_profile(self):
        linked = self.linked_worktree("linked-a")
        result = self.bootstrap_in(linked, "w1")
        self.assertEqual(result["project_knowledge"].get("contract_profile"), "knowledge-core/harness-v1")
        identity = result["project_knowledge"]["worktree_identity"]
        self.assertTrue((linked / identity["ref"]).is_file())
        self.assertTrue((linked / ".agents/orchestration/runtime/.knowledge-core-worktree-occupant.json").is_file())


    @unittest.skipUnless(default_live_enabled(), "Harness enrollment requires active v6")
    def test_vp010_legacy_nonterminal_occupies_linked_worktree(self):
        linked = self.linked_worktree("linked-a")
        legacy = self.template("wf_feature_development")
        legacy.update(workflow_id="legacy", workflow_definition_version=5)
        legacy["execution"].pop("project_knowledge", None)
        ref = linked / ".agents/orchestration/runtime/legacy.json"
        ref.parent.mkdir(parents=True, exist_ok=True)
        ref.write_bytes(canonical_bytes(legacy))
        before = ref.read_bytes()
        with self.assertRaisesRegex(CheckError, "legacy"):
            self.bootstrap_in(linked, "w1")
        self.assertEqual(ref.read_bytes(), before)
        self.assertFalse((ref.parent / ".knowledge-core-worktree-occupant.json").exists())

    @unittest.skipUnless(default_live_enabled(), "Harness enrollment requires active v6")
    def test_vp038_partial_bootstrap_publication_replays_exact_identity_and_occupant(self):
        from unittest.mock import patch
        import knowledge_worktree as worktree
        for stop_after in ("identity", "occupant"):
            with self.subTest(stop_after=stop_after):
                linked = self.linked_worktree("linked-" + stop_after)
                original = worktree.retain_exact
                def fail_after(root, ref, raw):
                    original(root, ref, raw)
                    if ((stop_after == "identity" and ref.endswith("core-worktree-identity.json"))
                            or (stop_after == "occupant" and ref == worktree.OCCUPANT)):
                        raise OSError("injected publication interruption")
                with patch.object(worktree, "retain_exact", side_effect=fail_after):
                    with self.assertRaisesRegex(OSError, "injected publication interruption"):
                        self.bootstrap_in(linked, "w1")
                state_ref = ".agents/orchestration/runtime/w1.json"
                identity = linked / worktree.identity_pointer(linked, "w1")["ref"]
                retained_identity = identity.read_bytes()
                occupant = linked / worktree.OCCUPANT
                retained_occupant = occupant.read_bytes() if occupant.exists() else None
                before = hashlib.sha256((linked / state_ref).read_bytes()).hexdigest()
                with patch("workflow_definition.HARNESS_ENROLLMENT_ENABLED", True):
                    result = publish(linked, state_ref, before)
                self.assertEqual(result["outcome"], "ready")
                self.assertEqual(identity.read_bytes(), retained_identity)
                if retained_occupant is not None:
                    self.assertEqual(occupant.read_bytes(), retained_occupant)
                worktree.verify_identity(linked, json.loads((linked / state_ref).read_bytes()))

    @unittest.skipUnless(default_live_enabled(), "Harness enrollment requires active v6")
    def test_vp038_hard_process_exit_requires_exact_lock_recovery_before_bootstrap_replay(self):
        import knowledge_worktree as worktree
        from runtime_state_publication import lock_path, guard_path
        from unittest.mock import patch
        for stop_after in ("identity", "occupant"):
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
import workflow_definition, knowledge_worktree
from knowledge_bootstrap import publish
workflow_definition.HARNESS_ENROLLMENT_ENABLED = True
original = knowledge_worktree.retain_exact
def stop(root, ref, raw):
    original(root, ref, raw)
    if ((sys.argv[4] == "identity" and ref.endswith("core-worktree-identity.json"))
            or (sys.argv[4] == "occupant" and ref == knowledge_worktree.OCCUPANT)):
        os._exit(73)
knowledge_worktree.retain_exact = stop
publish(Path(sys.argv[2]), ".agents/orchestration/runtime/w1.json", sys.argv[3])
"""
                run = subprocess.run([sys.executable, "-c", script, str(SCRIPTS), str(linked), sha, stop_after],
                                     capture_output=True, text=True, timeout=30)
                self.assertEqual(run.returncode, 73, run.stdout + run.stderr)
                self.assertEqual(target.read_bytes(), before)
                lock = lock_path(target)
                guard = guard_path(target)
                retained_lock = lock.read_bytes()
                retained_guard = guard.read_bytes()
                identity = linked / worktree.identity_pointer(linked, "w1")["ref"]
                retained_identity = identity.read_bytes()
                occupant = linked / worktree.OCCUPANT
                retained_occupant = occupant.read_bytes() if occupant.exists() else None
                with patch("workflow_definition.HARNESS_ENROLLMENT_ENABLED", True):
                    with self.assertRaises(FileExistsError):
                        publish(linked, ref, sha)
                self.assertEqual(lock.read_bytes(), retained_lock)
                def write_request(name, value):
                    path = identity.parent / name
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
                result = cli("activation-publish", write_request("lock-request.json", {"diagnostic": diagnostic}), "recover-lock")
                self.assertEqual(result["outcome"], "publication_lock_recovered")
                self.assertFalse(lock.exists())
                self.assertEqual(guard.read_bytes(), retained_guard)
                self.assertEqual(target.read_bytes(), before)
                self.assertEqual(identity.read_bytes(), retained_identity)
                if retained_occupant is not None:
                    self.assertEqual(occupant.read_bytes(), retained_occupant)
                with patch("workflow_definition.HARNESS_ENROLLMENT_ENABLED", True):
                    self.assertEqual(publish(linked, ref, sha)["outcome"], "ready")
                self.assertEqual(identity.read_bytes(), retained_identity)
                if retained_occupant is not None:
                    self.assertEqual(occupant.read_bytes(), retained_occupant)
                worktree.verify_identity(linked, json.loads(target.read_bytes()))

    @unittest.skipUnless(default_live_enabled(), "Harness enrollment requires active v6")
    def test_vp038_terminal_occupant_recovery_cli_drain_and_exact_replay(self):
        from workflow_definition import HARNESS_ENROLLMENT_ENABLED
        import knowledge_worktree as worktree
        self.assertFalse(HARNESS_ENROLLMENT_ENABLED, "fixture exercises enrollment-off drain")
        linked = self.linked_worktree("linked-a")
        self.bootstrap_in(linked, "w1")
        ref = ".agents/orchestration/runtime/w1.json"
        target = linked / ref
        occupant = linked / worktree.OCCUPANT
        owned = occupant.read_bytes()
        evidence = target.parent / "w1-evidence"
        def write_request(name, value):
            path = evidence / name
            raw = canonical_bytes(value)
            path.write_bytes(raw)
            return {"ref": path.relative_to(linked).as_posix(), "sha256": hashlib.sha256(raw).hexdigest()}
        preview = write_request("occupant-preview.json", {})
        def run(phase, request, operation=None):
            args = [sys.executable, str(SCRIPTS / "knowledge_runtime.py"), "--root", str(linked),
                    "--state", ref, "--phase", phase, "--core-request", request["ref"]]
            if operation:
                args += ["--publish-operation", operation, "--expected-state-sha256",
                         hashlib.sha256(target.read_bytes()).hexdigest()]
            p = subprocess.run(args, capture_output=True, text=True)
            return p.returncode, json.loads(p.stdout)
        code, out = run("core-recover-occupant", preview)
        self.assertNotEqual(code, 0, out)
        self.assertEqual(occupant.read_bytes(), owned)
        # A terminal label without actual transition provenance is not
        # release authority. Positive cleanup is tested on the real completed
        # candidate lifecycle in test_knowledge_candidate_integration.
        state = json.loads(target.read_bytes())
        state.update(current_state="CANCELLED", status="cancelled", active_agent=None)
        target.write_bytes(canonical_bytes(state))
        before = target.read_bytes()
        for field in ("correction_boundary", "correction_claim", "partial_recovery"):
            with self.subTest(outstanding=field):
                altered = json.loads(before)
                altered["execution"]["project_knowledge"][field] = preview
                target.write_bytes(canonical_bytes(altered))
                code, out = run("core-recover-occupant", preview)
                self.assertNotEqual(code, 0, out)
                self.assertEqual(occupant.read_bytes(), owned)
        target.write_bytes(before)
        code, out = run("core-recover-occupant", preview)
        self.assertNotEqual(code, 0, out)
        self.assertEqual(occupant.read_bytes(), owned)
        diagnostic = write_request("occupant-diagnostic.json", {
            "contract": "knowledge-core-occupant-recovery/v1", "workflow_id": "w1",
            "occupant": worktree.expected_occupant(linked, state),
            "identity": state["execution"]["project_knowledge"]["worktree_identity"],
            "state_sha256": hashlib.sha256(before).hexdigest()})
        request = write_request("occupant-request.json", {"diagnostic": diagnostic})
        code, out = run("activation-publish", request, "recover-occupant")
        self.assertNotEqual(code, 0, out)
        self.assertEqual(occupant.read_bytes(), owned)
        self.assertEqual(target.read_bytes(), before)
        code, out = run("activation-publish", request, "claim")
        self.assertNotEqual(code, 0, out)
        self.assertEqual(target.read_bytes(), before)

    @unittest.skipUnless(default_live_enabled(), "Harness enrollment requires active v6")
    def test_vp024_bootstrap_replay_checks_pinned_occupant(self):
        linked = self.linked_worktree("linked-a")
        first = self.bootstrap_in(linked, "w1")
        ref = ".agents/orchestration/runtime/w1.json"
        digest = hashlib.sha256((linked / ref).read_bytes()).hexdigest()
        self.assertEqual(publish(linked, ref, digest)["project_knowledge"], first["project_knowledge"])
        occupant = linked / ".agents/orchestration/runtime/.knowledge-core-worktree-occupant.json"
        occupant.unlink()
        with self.assertRaisesRegex(CheckError, "occupant changed"):
            publish(linked, ref, digest)
        self.assertFalse(occupant.exists())

    @unittest.skipUnless(default_live_enabled(), "Harness enrollment requires active v6")
    def test_vp010_occupied_worktree_refuses_a_second_workflow_naming_the_occupant(self):
        linked = self.linked_worktree("linked-a")
        self.bootstrap_in(linked, "w1")
        with self.assertRaises(CheckError) as refused:
            self.bootstrap_in(linked, "w2")
        self.assertIn("w1", str(refused.exception))

    @unittest.skipUnless(default_live_enabled(), "Harness enrollment requires active v6")
    def test_vp010_second_workflow_in_another_linked_worktree_is_admitted(self):
        self.bootstrap_in(self.linked_worktree("linked-a"), "w1")
        self.assertEqual(self.bootstrap_in(self.linked_worktree("linked-b"), "w2")["outcome"], "ready")

    @unittest.skipUnless(default_live_enabled(), "Harness enrollment requires active v6")
    def test_vp010_main_checkout_refuses_enrollment(self):
        self.linked_worktree("linked-a")
        with self.assertRaisesRegex(CheckError, "linked_worktree_required"):
            self.bootstrap_in(self.root, "w3")

    def test_vp010_vp040_enrollment_off_bootstrap_is_unprofiled_without_identity_or_occupant(self):
        linked = self.linked_worktree("linked-a")
        result = self.bootstrap_in(linked, "w1", enrolled=False)
        knowledge = result["project_knowledge"]
        self.assertNotEqual(knowledge.get("contract_profile"), "knowledge-core/harness-v1")
        self.assertNotIn("worktree_identity", knowledge)
        self.assertFalse((linked / ".agents/orchestration/runtime/.knowledge-core-worktree-occupant.json").exists())


    def test_vp024_harness_enrollment_with_a_b_switch_is_a_configuration_error(self):
        from unittest.mock import patch
        linked = self.linked_worktree("linked-a")
        with patch("workflow_definition.B1_PROFILE_WRITER_ENABLED", True):
            with self.assertRaisesRegex((CheckError, ValueError), "(?i)configuration"):
                self.bootstrap_in(linked, "w1")

    @unittest.skipUnless(default_live_enabled(), "Active v6 bootstrap profile parity")
    def test_checked_bootstrap_replay_uses_pinned_not_fresh_profile(self):
        from unittest.mock import patch
        from knowledge_bootstrap import publish_checked
        from workflow_definition import HARNESS_CONTRACT_PROFILE
        for enrolled in (False, True):
            with self.subTest(enrolled=enrolled):
                linked = self.linked_worktree("profile-replay-" + str(enrolled))
                result = self.bootstrap_in(linked, "w1", enrolled=enrolled)
                ref = ".agents/orchestration/runtime/w1.json"
                target = linked / ref
                original = target.read_bytes()
                policy = linked / result["project_knowledge"]["policy"]["ref"]
                policy_bytes = policy.read_bytes()
                occupant = linked / ".agents/orchestration/runtime/.knowledge-core-worktree-occupant.json"
                occupant_bytes = occupant.read_bytes() if occupant.exists() else None
                self.assertEqual(result["project_knowledge"].get("contract_profile"),
                                 HARNESS_CONTRACT_PROFILE if enrolled else None)
                # Replay cannot consult fresh switches even if future enrollment
                # has become incompatible. Fresh initialization still refuses.
                with patch("workflow_definition.HARNESS_ENROLLMENT_ENABLED", True), \
                     patch("workflow_definition.B3_PROFILE_WRITER_ENABLED", True):
                    replay = publish_checked(linked, ref, hashlib.sha256(original).hexdigest())
                    self.assertEqual(replay["outcome"], "already_initialized")
                    self.assertEqual(replay["project_knowledge"], result["project_knowledge"])
                    fresh = self.template("wf_feature_development")
                    fresh["workflow_id"] = "fresh"
                    fresh_ref = ".agents/orchestration/runtime/fresh.json"
                    fresh_path = linked / fresh_ref
                    fresh_raw = canonical_bytes(fresh)
                    fresh_path.write_bytes(fresh_raw)
                    with self.assertRaisesRegex((CheckError, ValueError), "(?i)configuration"):
                        publish_checked(linked, fresh_ref, hashlib.sha256(fresh_raw).hexdigest())
                    self.assertEqual(fresh_path.read_bytes(), fresh_raw)
                    # Rejection diagnostics may be retained; no enrollment
                    # artifacts or policy snapshots may be published.
                    fresh_evidence = linked / ".agents/orchestration/runtime/fresh-evidence"
                    for name in ("knowledge-policy.json", "core-retry-policy.json",
                                 "core-worktree-identity.json"):
                        self.assertFalse((fresh_evidence / name).exists())
                    self.assertTrue(all(p.name.startswith("core-publication-rejected-")
                                        for p in fresh_evidence.glob("*")))
                self.assertEqual(target.read_bytes(), original)
                self.assertEqual(policy.read_bytes(), policy_bytes)
                self.assertEqual(occupant.read_bytes() if occupant.exists() else None, occupant_bytes)
                self.assertFalse((linked / ".agents/orchestration/runtime/w1-evidence/core-retry-policy.json").exists())

    def test_b3_policy_pin_fresh_bootstrap_and_config_drift(self):
        from unittest.mock import patch
        from workflow_definition import B3_CONTRACT_PROFILE, default_live_enabled, require_profile_writer
        if not default_live_enabled():
            self.skipTest("B3 writer is not available in staged v5")
        config=self.root/".agents/orchestration/retry-policy.json"
        config.write_text(json.dumps({"workflows":{"wf_feature_development":{"limits":{"max_execution_attempts":1}}}}))
        with patch("workflow_definition.B3_PROFILE_WRITER_ENABLED",True):
            first=publish(self.root,self.ref,self.digest())
        k=first["project_knowledge"]
        self.assertEqual(k["contract_profile"],B3_CONTRACT_PROFILE)
        self.assertEqual(k["retry_policy"]["effective"]["max_execution_attempts"],1)
        config.write_text("{}")
        self.assertEqual(publish(self.root,self.ref,self.digest())["project_knowledge"],k)
        snapshot=self.root/k["retry_policy_ref"]["ref"]
        self.assertTrue(snapshot.is_file())
        from knowledge_retry_policy import pin
        forged=json.loads(self.path.read_text(encoding="utf-8"))
        fk=forged["execution"]["project_knowledge"]
        fk["retry_policy"]=pin("fixture","wf_feature_development",fk["policy"])
        self.path.write_bytes(canonical_bytes(forged))
        with self.assertRaisesRegex(CheckError,"immutable bootstrap snapshot"):
            publish(self.root,self.ref,self.digest())
        with self.assertRaisesRegex(ValueError,"staged"):
            require_profile_writer(k)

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
