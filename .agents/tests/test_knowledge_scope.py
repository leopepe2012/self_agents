"""B02 scope evidence: temporary Git and real checker/adapter fixtures."""
from __future__ import annotations

import json
import subprocess
import sys
import unittest
from pathlib import Path

from test_check_knowledge_targets import Workspace, REPO_ROOT, WORKFLOW_ID, SCRIPT, sha256
sys.path.insert(0, str(REPO_ROOT / ".agents/scripts"))
from check_knowledge_targets import (
    CheckError, make_scope_check, read_scope_check, verify_scope_controls,
    scope_matches_intent, capture_v2_baseline, changed_paths_v2,
)


class ScopeEvidenceTests(unittest.TestCase):
    def setUp(self):
        self.ws = Workspace(self, index=False)
        self.root = self.ws.root
        self.workflow = WORKFLOW_ID
        self.folder = f".agents/orchestration/runtime/{self.workflow}-evidence/"
        with (self.root / ".git/info/exclude").open("a", encoding="utf-8") as handle:
            handle.write("\n.agents/orchestration/runtime/\n")
        self.plan = ".agents/plans/b02/implementation.md"
        self.spec = ".agents/plans/b02/spec.md"
        self.verification = ".agents/plans/b02/verification.md"
        self.source = "src/refund/new.py"
        self.artifacts = {"implementation_plan": self.plan, "spec": self.spec,
                          "verification_plan": self.verification}
        for path in (self.plan, self.spec, self.verification):
            self.ws.write(path, "# initial\n")
        # Fixture may ignore plan artifacts: force-add exactly these controls.
        self.git("add", "-f", "--", self.plan, self.spec, self.verification)
        self.ws.commit("tracked planning controls")
        self.schedule = self.folder + "schedule.json"
        self.save(self.schedule, {"writer_dispatch_id": "writer",
                                  "before_writer_dispatch_ids": ["prep", "pre"]})

    def git(self, *args):
        subprocess.run(["git", *args], cwd=self.root, check=True, capture_output=True)

    def save(self, path, obj):
        self.ws.write(path, json.dumps(obj, sort_keys=True))
        return sha256((self.root / path).read_bytes())

    def check(self, *, controls=None, paths=None, staging=True):
        return make_scope_check(self.root, self.workflow, self.plan, "a"*64,
                                paths if paths is not None else [self.source],
                                self.artifacts, controls if controls is not None else [self.plan],
                                self.schedule if staging else None)

    def pin(self, checked):
        ref = self.folder + "scope.json"
        return ref, self.save(ref, checked)

    def test_exact_controls_and_schedule(self):
        checked = self.check(controls=[self.plan, self.spec])
        ref, digest = self.pin(checked)
        self.assertEqual(read_scope_check(self.root, self.workflow, ref, digest), checked)
        verify_scope_controls(self.root, checked)
        self.assertEqual(checked["staging_schedule"]["before_writer_dispatch_ids"], ["prep", "pre"])
        self.assertEqual(checked["controls"][self.plan]["kind"], "tracked_plan")

    def test_no_blanket_or_protected_exemptions(self):
        sibling = ".agents/plans/b02/unrelated.md"
        self.ws.write(sibling, "# unrelated")
        self.git("add", "-f", "--", sibling)
        self.ws.commit("unrelated tracked Markdown")
        for ref in (sibling, self.verification, "docs/domain/index.md",
                    ".agents/project-knowledge.json", self.folder + "../other.json"):
            with self.subTest(ref=ref), self.assertRaises(CheckError):
                self.check(controls=[ref])
        with self.assertRaises(CheckError):
            self.check(controls=[self.plan], paths=[self.plan])
        with self.assertRaises(CheckError):
            self.check(paths=["src/**"])
        with self.assertRaises(CheckError):
            self.check(paths=[self.source, self.source.upper()])

    def test_control_mutation_and_schedule_substitution(self):
        checked = self.check()
        ref, digest = self.pin(checked)
        self.ws.write(self.plan, "# changed")
        with self.assertRaises(CheckError):
            verify_scope_controls(self.root, checked)
        self.save(self.schedule, {"writer_dispatch_id": "different", "before_writer_dispatch_ids": ["prep"]})
        with self.assertRaises(CheckError):
            read_scope_check(self.root, self.workflow, ref, digest)

    def test_schedule_absent_and_intent_mismatch(self):
        checked = self.check(staging=False)
        ref, digest = self.pin(checked)
        intent = {key: checked[key] for key in ("plan_ref", "plan_digest", "planned_paths",
                                               "staging_ref", "staging_digest", "staging_schedule")}
        intent.update(workflow_id=self.workflow, control_paths=[self.plan],
                      scope_check_ref=ref, scope_check_digest=digest)
        self.assertEqual(scope_matches_intent(self.root, intent, current=True), checked)
        intent["planned_paths"] = ["src/other.py"]
        with self.assertRaises(CheckError):
            scope_matches_intent(self.root, intent)

    def test_runtime_control_must_be_ignored_untracked(self):
        ref = self.folder + "diagnostic.json"
        self.save(ref, {})
        self.assertEqual(self.check(controls=[ref])["controls"][ref]["kind"], "ignored_runtime")
        self.git("add", "-f", "--", ref)
        self.ws.commit("tracked runtime control")
        with self.assertRaises(CheckError):
            self.check(controls=[ref])

    def test_sparse_and_hidden_index_block_even_without_capture(self):
        self.git("config", "core.sparseCheckout", "true")
        with self.assertRaises(CheckError):
            self.check(staging=False)
        self.git("config", "core.sparseCheckout", "false")
        self.git("update-index", "--assume-unchanged", self.plan)
        with self.assertRaises(CheckError):
            self.check(staging=False)

    def run_cli(self, script, *args, success=True):
        result = subprocess.run([sys.executable, str(script), *args, "--root", str(self.root)],
                                cwd=self.root, capture_output=True, text=True, encoding="utf-8")
        if success:
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        else:
            self.assertNotEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertFalse(result.stderr, result.stderr)
        return json.loads(result.stdout)

    def test_disabled_candidate_cli_scope_intent_and_reconcile(self):
        from knowledge_bootstrap import canonical_bytes, fragment
        from workflow_definition import DEFAULT_DEFINITION_VERSION
        self.ws.write(".agents/project-knowledge.json", '{"mode":"disabled"}')
        status = self.run_cli(SCRIPT, "status", "--contract", "v2")
        raw = canonical_bytes(status["policy_snapshot"])
        policy = self.folder + "knowledge-policy.json"
        self.ws.write(policy, raw.decode("utf-8"))
        policy_hash = sha256(raw)
        state_ref = f".agents/orchestration/runtime/{self.workflow}.json"
        self.save(state_ref, {"workflow_id": self.workflow, "workflow_name": "wf_feature_development",
                             "workflow_definition_version": DEFAULT_DEFINITION_VERSION,
                             "current_state": "PLANNING", "artifacts": self.artifacts,
                             "execution": {"project_knowledge": fragment({"ref": policy, "sha256": policy_hash})}})
        adapter = REPO_ROOT / ".agents/scripts/knowledge_runtime.py"
        from workflow_definition import default_live_enabled
        if default_live_enabled():
            denied=self.run_cli(adapter,"--state",state_ref,"--phase","scope-plan",
                                "--implementation-plan",self.plan,"--planned-path",self.source,
                                "--control-path",self.plan,"--staging-ref",self.schedule,success=False)
            self.assertIn("binding",denied["findings"][0]["detail"])
            from knowledge_lifecycle import BINDING
            self.save(BINDING,{"contract":"knowledge-core-session-binding/v1","workflow_id":self.workflow,
                               "state_ref":state_ref,"workspace":str(self.root.resolve()),"session_sha256":"a"*64})
        scope = self.run_cli(adapter, "--state", state_ref, "--phase", "scope-plan",
                             "--implementation-plan", self.plan, "--planned-path", self.source,
                             "--control-path", self.plan, "--staging-ref", self.schedule)
        self.assertFalse(scope["transition_authorized"])
        scope_ref, scope_hash = self.pin(scope["scope_check"])
        baseline = self.folder + "aggregate.json"
        baseline_hash = self.save(baseline, capture_v2_baseline(self.root))
        args = ["intent", "--contract", "v2", "--workflow-id", self.workflow,
                "--implementation-plan", self.plan,
                "--approved-plan-sha256", sha256((self.root / self.plan).read_bytes()),
                "--approval-ref", "approved-fixture", "--baseline", baseline,
                "--baseline-sha256", baseline_hash, "--policy-snapshot", policy,
                "--policy-snapshot-sha256", policy_hash, "--planned-path", self.source,
                "--control-path", self.plan, "--scope-check", scope_ref,
                "--scope-check-sha256", scope_hash]
        # Omitting the approved schedule must fail, even if the policy is inactive.
        self.run_cli(SCRIPT, *args, success=False)
        result = self.run_cli(SCRIPT, *args, "--staging-ref", self.schedule)
        self.assertEqual(result["outcome"], "not_enabled")
        intent = self.folder + "intent.json"
        intent_hash = self.save(intent, result["knowledge_intent"])
        reconcile = ["reconcile", "--contract", "v2", "--phase", "result",
                     "--workflow-id", self.workflow, "--intent", intent,
                     "--intent-sha256", intent_hash, "--dispatch-baseline", baseline,
                     "--dispatch-baseline-sha256", baseline_hash]
        self.ws.write(self.source, "approved delivery")
        self.assertEqual(self.run_cli(SCRIPT, *reconcile)["outcome"], "not_enabled")
        self.ws.write(self.verification, "# unauthorized verification edit")
        self.run_cli(SCRIPT, *reconcile, success=False)
        self.ws.write(self.verification, "# initial\n")
        self.save(self.schedule, {"writer_dispatch_id": "substituted", "before_writer_dispatch_ids": []})
        self.run_cli(SCRIPT, *reconcile, success=False)

    def test_index_only_control_change_blocks(self):
        checked = self.check()
        self.ws.write(self.plan, "# staged replacement\n")
        self.git("add", "--", self.plan)
        self.ws.write(self.plan, "# initial\n")
        with self.assertRaises(CheckError):
            verify_scope_controls(self.root, checked)
        with self.assertRaises(CheckError):
            self.check()

    def test_staged_only_and_unborn_repository_block(self):
        self.ws.write(self.plan, "# staged change\n")
        self.git("add", "--", self.plan)
        with self.assertRaises(CheckError):
            self.check()
        # A Git worktree with no commit cannot supply a baseline.
        from tempfile import TemporaryDirectory
        with TemporaryDirectory() as temp:
            root = Path(temp).resolve()
            subprocess.run(["git", "init", "-q"], cwd=root, check=True, capture_output=True)
            with self.assertRaises(CheckError):
                capture_v2_baseline(root)

    def test_preexisting_dirty_support_not_attributed_to_delivery(self):
        self.ws.write(self.spec, "# preapproval support")
        baseline = capture_v2_baseline(self.root)
        ref = self.folder + "aggregate.json"
        self.save(ref, baseline)
        self.assertEqual(changed_paths_v2(self.root, ref), set())
        self.ws.write(self.source, "delivery")
        self.assertEqual(changed_paths_v2(self.root, ref), {self.source})


if __name__ == "__main__":
    unittest.main()
