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
from knowledge_bootstrap import canonical_bytes, publish, propose
from workflow_definition import definition_error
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

    def test_pinned_profile_fresh_bootstrap_and_no_downgrade(self):
        from unittest.mock import patch
        from workflow_definition import B1_CONTRACT_PROFILE, default_live_enabled
        if not default_live_enabled():
            self.skipTest("B1 writer is not available in the staged v5 fixture")
        with patch("workflow_definition.B1_PROFILE_WRITER_ENABLED",True):
            proposal=publish(self.root,self.ref,self.digest())
        self.assertEqual(proposal["project_knowledge"]["contract_profile"],B1_CONTRACT_PROFILE)
        original=self.path.read_bytes()
        again=publish(self.root,self.ref,self.digest())
        self.assertEqual(again["project_knowledge"]["contract_profile"],B1_CONTRACT_PROFILE)
        self.assertEqual(self.path.read_bytes(),original)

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

    def test_vp010_vp024_linked_bootstrap_pins_harness_profile(self):
        linked = self.linked_worktree("linked-a")
        result = self.bootstrap_in(linked, "w1")
        self.assertEqual(result["project_knowledge"].get("contract_profile"), "knowledge-core/harness-v1")
        identity = result["project_knowledge"]["worktree_identity"]
        self.assertTrue((linked / identity["ref"]).is_file())
        self.assertTrue((linked / ".agents/orchestration/runtime/.knowledge-core-worktree-occupant.json").is_file())

    def test_vp010_occupied_worktree_refuses_a_second_workflow_naming_the_occupant(self):
        linked = self.linked_worktree("linked-a")
        self.bootstrap_in(linked, "w1")
        with self.assertRaises(CheckError) as refused:
            self.bootstrap_in(linked, "w2")
        self.assertIn("w1", str(refused.exception))

    def test_vp010_second_workflow_in_another_linked_worktree_is_admitted(self):
        self.bootstrap_in(self.linked_worktree("linked-a"), "w1")
        self.assertEqual(self.bootstrap_in(self.linked_worktree("linked-b"), "w2")["outcome"], "ready")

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
