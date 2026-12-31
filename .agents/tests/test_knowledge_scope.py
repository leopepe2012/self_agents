"""B02 scope evidence: temporary Git and real checker/adapter fixtures."""
from __future__ import annotations

import contextlib
import json
import subprocess
import sys
import os
import shutil
import unittest
from pathlib import Path
from unittest import mock

from test_check_knowledge_targets import Workspace, REPO_ROOT, WORKFLOW_ID, SCRIPT, sha256
RUNTIME = ".agents/orchestration/runtime/"
sys.path.insert(0, str(REPO_ROOT / ".agents/scripts"))
import check_knowledge_targets as ckt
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

    def git(self, *args):
        subprocess.run(["git", *args], cwd=self.root, check=True, capture_output=True)

    def save(self, path, obj):
        self.ws.write(path, json.dumps(obj, sort_keys=True))
        return sha256((self.root / path).read_bytes())

    def check(self, *, controls=None, paths=None):
        return make_scope_check(self.root, self.workflow, self.plan, "a"*64,
                                paths if paths is not None else [self.source],
                                self.artifacts, controls if controls is not None else [self.plan])

    def pin(self, checked):
        ref = self.folder + "scope.json"
        return ref, self.save(ref, checked)

    def kgf_accept(self, description, fn, *args, **kwargs):
        """Run approved accepting behavior; an unexpected refusal is a failed assertion."""
        try:
            return fn(*args, **kwargs)
        except CheckError as exc:
            self.fail(f"{description} was refused: {exc}")

    def test_exact_controls(self):
        checked = self.kgf_accept("committed control scope", self.check, controls=[self.plan, self.spec])
        ref, digest = self.pin(checked)
        self.assertEqual(read_scope_check(self.root, self.workflow, ref, digest), checked)
        self.kgf_accept("committed control verification", verify_scope_controls, self.root, checked)
        control = checked["controls"][self.plan]
        self.assertEqual(control["kind"], "worktree_plan")
        self.assertIsNone(control["index_entry"])
        self.assertEqual(control["entry"]["sha256"], sha256((self.root / self.plan).read_bytes()))

    def test_no_blanket_or_protected_exemptions(self):
        sibling = ".agents/plans/b02/unrelated.md"
        self.ws.write(sibling, "# unrelated")
        self.git("add", "-f", "--", sibling)
        self.ws.commit("unrelated tracked Markdown")
        for ref in (sibling, self.verification, ".agents/domain/index.md",
                    ".agents/project-knowledge.json", self.folder + "../other.json"):
            with self.subTest(ref=ref), self.assertRaises(CheckError):
                self.check(controls=[ref])
        with self.assertRaises(CheckError):
            self.check(controls=[self.plan], paths=[self.plan])
        with self.assertRaises(CheckError):
            self.check(paths=["src/**"])
        with self.assertRaises(CheckError):
            self.check(paths=[self.source, self.source.upper()])
        # Bracket-free and bracket spellings, so one refusal cannot hide the other.
        for path in ("src/x/../x.ts", "src/*.ts", "src/x?.ts", ".git/config", RUNTIME + "x.ts",
                     "src/[id]/../x.ts", "src/[id]/*.ts", "src/[id]/x?.ts"):
            with self.subTest(path=path), self.assertRaises(CheckError):
                self.check(paths=[path])
        # Literal Next.js routes survive the receipt, before and after the file exists.
        for route in ("src/app/[id]/page.tsx", "src/app/[...slug]/page.tsx",
                      "src/app/[[...slug]]/page.tsx"):
            for created in (False, True):
                if created:
                    self.ws.write(route, "export default 1\n")
                with self.subTest(route=route, created=created):
                    checked = self.kgf_accept(route, self.check, paths=[route])
                    self.assertEqual(checked["planned_paths"], [route])
                    ref, digest = self.pin(checked)
                    self.assertEqual(read_scope_check(self.root, self.workflow, ref, digest), checked)

    def test_w05d_protected_planning_refs_are_not_delivery_scope(self):
        # Real temporary Git. A verification-plan reference in a planning
        # document is a read, not a delivery path or a control exemption.
        self.ws.write(self.plan, "# verification input: "+self.verification+"\n")
        checked=self.check(controls=[self.plan])
        self.assertEqual(checked["planned_paths"],[self.source])
        self.assertNotIn(self.verification,checked["controls"])
        ref,digest=self.pin(checked)
        self.assertEqual(read_scope_check(self.root,self.workflow,ref,digest),checked)
        # Even without a declared control, the actual runtime slot remains
        # protected. Do not infer a broader exemption from a path reference.
        self.artifacts["tasks"]=".agents/plans/b02/tasks.md"
        self.ws.write(self.artifacts["tasks"],"# tasks\n")
        for slot in ("implementation_plan","spec","tasks","verification_plan"):
            path=self.artifacts[slot]
            for candidate in (path,path.upper()):
                with self.subTest(slot=slot,path=candidate),self.assertRaisesRegex(
                        CheckError,"Protected planning artifact is a read-only reference"):
                    self.check(controls=[],paths=[self.source,candidate])
        self.assertEqual(self.check(controls=[self.plan])["planned_paths"],[self.source])

    def test_control_mutation_is_refused(self):
        checked = self.check()
        self.ws.write(self.plan, "# changed")
        with self.assertRaises(CheckError):
            verify_scope_controls(self.root, checked)

    def test_intent_mismatch(self):
        checked = self.check()
        ref, digest = self.pin(checked)
        intent = {key: checked[key] for key in ("plan_ref", "plan_digest", "planned_paths")}
        intent.update(workflow_id=self.workflow, control_paths=[self.plan],
                      scope_check_ref=ref, scope_check_digest=digest)
        self.assertEqual(scope_matches_intent(self.root, intent, current=True), checked)
        intent["planned_paths"] = ["src/other.py"]
        with self.assertRaises(CheckError):
            scope_matches_intent(self.root, intent)

    def test_w02_preparation_outputs_are_evidence_not_delivery_or_core_control(self):
        from knowledge_stage_evidence import preparation_artifact_pointer
        state={"workflow_id":self.workflow}
        manifest=self.folder+"codebase-preparation.json"
        compile_ref=self.folder+"compile-validation.json"
        baseline=self.folder+"baseline.json"
        self.save(baseline,capture_v2_baseline(self.root))
        for ref in (manifest,compile_ref):
            digest=self.save(ref,{"fixture":True})
            self.assertEqual(preparation_artifact_pointer(self.root,state,ref),{"ref":ref,"sha256":digest})
        self.ws.write(self.source,"production mutation")
        self.assertEqual(changed_paths_v2(self.root,baseline),{self.source})
        for ref in (self.folder+"core-transition-forged.json",self.plan,
                    RUNTIME+"foreign-evidence/compile.json"):
            self.save(ref,{})
            with self.assertRaises(CheckError):
                preparation_artifact_pointer(self.root,state,ref)
        self.git("add","-f","--",compile_ref)
        with self.assertRaises(CheckError):
            preparation_artifact_pointer(self.root,state,compile_ref)
        self.assertIn(compile_ref,changed_paths_v2(self.root,baseline))

    def test_runtime_control_must_be_ignored_untracked(self):
        ref = self.folder + "diagnostic.json"
        self.save(ref, {})
        self.assertEqual(self.check(controls=[ref])["controls"][ref]["kind"], "ignored_runtime")
        self.git("add", "-f", "--", ref)
        self.ws.commit("tracked runtime control")
        with self.assertRaises(CheckError):
            self.check(controls=[ref])

    # ---- membership-pass baseline (CI git-query batching VP-001..VP-005) ----
    REFUSAL = "Runtime evidence must be ignored and untracked"

    def outcome(self, root, ref):
        """None when accepted, else (code, message, path) of the CheckError."""
        try:
            ckt.ignored_runtime_ref(root, self.workflow, ref)
        except CheckError as exc:
            return (exc.code, str(exc), exc.path)
        return None

    def counted(self, call):
        """(result, number of git subprocesses) of call(); wraps subprocess.run without any production hook."""
        real, argvs = subprocess.run, []

        def spy(argv, *args, **kwargs):
            if argv and argv[0] == "git":
                argvs.append(list(argv))
            return real(argv, *args, **kwargs)

        with mock.patch.object(ckt.subprocess, "run", spy):
            return call(), len(argvs)

    def in_pass(self, call):
        with ckt.evidence_membership_pass():
            return call()

    def test_vp001_tracked_runtime_ref_refused_with_exact_error_in_and_out_of_pass(self):
        ref = self.folder + "diagnostic.json"
        self.save(ref, {})
        self.git("add", "-f", "--", ref)
        self.ws.commit("tracked runtime ref")
        expected = ("scope_evidence_invalid", self.REFUSAL, ref)
        self.assertEqual(self.outcome(self.root, ref), expected)
        self.assertEqual(self.in_pass(lambda: self.outcome(self.root, ref)), expected)

    def test_vp002_untracked_not_ignored_runtime_ref_refused_in_and_out_of_pass(self):
        ws = Workspace(self, index=False)  # no runtime exclude entry
        ref = self.folder + "diagnostic.json"
        ws.write(ref, "{}")
        expected = ("scope_evidence_invalid", self.REFUSAL, ref)
        self.assertEqual(self.outcome(ws.root, ref), expected)
        self.assertEqual(self.in_pass(lambda: self.outcome(ws.root, ref)), expected)

    def test_vp003_check_order_and_live_filesystem_check_preserved_in_pass(self):
        ref = self.folder + "r.json"
        foreign = f".agents/orchestration/runtime/{WORKFLOW_ID}x-evidence/r.json"
        noncanonical = self.folder + "../r.json"
        self.save(ref, {})

        def replace_by_dir():
            (self.root / ref).unlink()
            (self.root / ref).mkdir()

        def run(use_pass):
            if (self.root / ref).is_dir():
                (self.root / ref).rmdir()
            self.save(ref, {})
            results = {}
            with (ckt.evidence_membership_pass() if use_pass else contextlib.nullcontext()):
                self.assertIsNone(self.outcome(self.root, ref))
                replace_by_dir()
                results["dir"] = self.counted(lambda: self.outcome(self.root, ref))
                results["foreign"] = self.counted(lambda: self.outcome(self.root, foreign))
                results["noncanonical"] = self.counted(lambda: self.outcome(self.root, noncanonical))
            return results

        live, inside = run(False), run(True)
        for name in ("dir", "foreign", "noncanonical"):
            self.assertEqual(inside[name][0], live[name][0], name)
            self.assertIsNotNone(inside[name][0], name)
        self.assertEqual(inside["foreign"][1], 0)
        self.assertEqual(inside["noncanonical"][1], 0)

    def test_vp004_membership_changes_between_passes_are_observed(self):
        ref = self.folder + "r.json"
        refused = ("scope_evidence_invalid", self.REFUSAL, ref)
        self.save(ref, {})
        with ckt.evidence_membership_pass():
            with ckt.evidence_membership_pass():
                self.assertIsNone(self.outcome(self.root, ref))
            self.assertIsNone(self.outcome(self.root, ref))
        self.git("add", "-f", "--", ref)
        self.ws.commit("track")
        with ckt.evidence_membership_pass():
            self.assertEqual(self.outcome(self.root, ref), refused)
        self.git("rm", "--cached", "-q", "--", ref)
        self.ws.commit("untrack")
        with ckt.evidence_membership_pass():
            self.assertIsNone(self.outcome(self.root, ref))
        # no pass active after the outermost block: a call issues a live git query
        self.assertGreaterEqual(self.counted(lambda: self.outcome(self.root, ref))[1], 1)

    def test_vp004_same_sequences_without_a_pass(self):
        ref = self.folder + "r.json"
        self.save(ref, {})
        self.assertIsNone(self.outcome(self.root, ref))
        self.git("add", "-f", "--", ref)
        self.ws.commit("track")
        self.assertEqual(self.outcome(self.root, ref), ("scope_evidence_invalid", self.REFUSAL, ref))
        self.git("rm", "--cached", "-q", "--", ref)
        self.ws.commit("untrack")
        self.assertIsNone(self.outcome(self.root, ref))

    def test_vp005_pass_costs_constant_git_subprocesses_with_equal_outcomes(self):
        names = [f"ref{i:02}.json" for i in range(17)] + ["with space.json", "caf\u00e9.json", "nested/dir/deep.json"]
        refs = [self.folder + n for n in names]
        for ref in refs:
            self.save(ref, {})
        tracked = self.folder + "tracked.json"
        self.save(tracked, {})
        self.git("add", "-f", "--", tracked)
        self.ws.commit("tracked ref")
        absent = self.folder + "absent.json"
        every = refs + [tracked]

        baseline, calls = self.counted(lambda: [self.outcome(self.root, r) for r in every])
        self.assertGreaterEqual(calls, len(every))  # no pass: at least one git call per ref
        self.assertEqual(baseline[-1], ("scope_evidence_invalid", self.REFUSAL, tracked))
        self.assertEqual(baseline[:-1], [None] * len(refs))

        def twice():
            return [self.outcome(self.root, r) for r in every], [self.outcome(self.root, r) for r in every]

        (first, second), calls = self.counted(lambda: self.in_pass(twice))
        self.assertEqual((first, second), (baseline, baseline))
        self.assertLessEqual(calls, 2, "existing refs must cost a constant number of git subprocesses per pass")

        with ckt.evidence_membership_pass():
            self.assertIsNone(self.counted(lambda: self.outcome(self.root, refs[0]))[0])  # prime
            result, calls = self.counted(lambda: self.outcome(self.root, absent))
            self.assertLessEqual(calls, 1)
            self.assertIsNone(result)
            self.save(absent, {})
            result, calls = self.counted(lambda: self.outcome(self.root, absent))
            self.assertIsNone(result)
            self.assertEqual(calls, 0)

    def test_negated_ignore_rules_give_same_outcome_in_and_out_of_pass(self):
        ref = self.folder + "r.json"
        self.save(ref, {})
        with (self.root / ".git/info/exclude").open("a", encoding="utf-8") as handle:
            handle.write("!" + ref + "\n")  # parent directory stays excluded: re-include has no effect
        self.assertIsNone(self.outcome(self.root, ref))
        self.assertIsNone(self.in_pass(lambda: self.outcome(self.root, ref)))
        ws = Workspace(self, index=False)  # file-level rule fully re-included: ref is not ignored
        with (ws.root / ".git/info/exclude").open("a", encoding="utf-8") as handle:
            handle.write(f"\n{RUNTIME}**/*.json\n!{ref}\n")
        ws.write(ref, "{}")
        expected = ("scope_evidence_invalid", self.REFUSAL, ref)
        self.assertEqual(self.outcome(ws.root, ref), expected)
        self.assertEqual(self.in_pass(lambda: self.outcome(ws.root, ref)), expected)

    def test_malformed_membership_output_is_git_unavailable(self):
        ref = self.folder + "r.json"
        self.save(ref, {})
        real = ckt.git

        def fake(root, *args, **kwargs):
            if "--stdin" in args:
                return mock.Mock(stdout=b"a\0b\0c\0", returncode=0)
            return real(root, *args, **kwargs)

        with mock.patch.object(ckt, "git", fake), self.assertRaises(CheckError) as caught:
            self.in_pass(lambda: ckt.ignored_runtime_ref(self.root, self.workflow, ref))
        self.assertEqual(caught.exception.code, "git_unavailable")

    def test_pass_state_is_reset_after_exception(self):
        with self.assertRaises(RuntimeError):
            with ckt.evidence_membership_pass():
                self.assertIsNotNone(ckt._MEMBERSHIP_PASS.get())
                raise RuntimeError("boom")
        self.assertIsNone(ckt._MEMBERSHIP_PASS.get())

    def test_tracked_child_of_ref_is_ambiguous_in_and_out_of_pass(self):
        ref = self.folder + "r.json"
        self.save(ref + "/child", {})
        self.git("add", "-f", "--", ref + "/child")
        self.ws.commit("tracked child")
        shutil.rmtree(self.root / ref)  # live check passes; only the index is ambiguous
        outside = self.outcome(self.root, ref)
        self.assertIsNotNone(outside)
        self.assertIn("Ambiguous", outside[1])
        self.assertEqual(self.in_pass(lambda: self.outcome(self.root, ref)), outside)

    def link(self, target, link):
        """Symlink, or a Windows junction when symlinks are unprivileged; skip if neither works."""
        try:
            os.symlink(target, link, target_is_directory=True)
        except (OSError, NotImplementedError):
            if os.name != "nt":
                self.skipTest("symlinks unsupported")
            import _winapi
            _winapi.CreateJunction(str(target), str(link))

    def assert_pass_equals_live(self, refs, linked):
        """Pass outcome equals live outcome while Git fails like a real symlink (exit 128 'beyond a
        symbolic link') for any --stdin batch naming a path under `linked`; junctions don't trigger it on Windows."""
        live = [self.outcome(self.root, r) for r in refs]
        real = ckt.git

        def spy(root, *args, **kwargs):
            if "--stdin" in args and linked.encode() in kwargs.get("input", b""):
                raise CheckError("git_unavailable", "fatal: pathspec is beyond a symbolic link")
            return real(root, *args, **kwargs)

        with mock.patch.object(ckt, "git", spy):
            self.assertEqual(self.in_pass(lambda: [self.outcome(self.root, r) for r in refs]), live)
        return live

    def test_linked_subfolder_does_not_break_clean_sibling_in_pass(self):
        ref = self.folder + "ok.json"
        self.save(ref, {})
        (self.root / "elsewhere").mkdir()
        (self.root / "elsewhere/x.json").write_text("{}", encoding="utf-8")
        self.link(self.root / "elsewhere", self.root / (self.folder + "linked"))
        self.assertEqual(self.assert_pass_equals_live([ref], 'linked/'), [None])

    def test_linked_evidence_folder_does_not_break_workflow_state_ref_in_pass(self):
        state = f".agents/orchestration/runtime/{self.workflow}.json"
        self.save(state, {})
        (self.root / "elsewhere").mkdir()
        (self.root / "elsewhere/x.json").write_text("{}", encoding="utf-8")
        self.link(self.root / "elsewhere", self.root / self.folder.rstrip("/"))
        self.assertEqual(self.assert_pass_equals_live([state], 'x.json'), [None])


    def test_sparse_and_hidden_index_block_even_without_capture(self):
        self.git("config", "core.sparseCheckout", "true")
        with self.assertRaises(CheckError):
            self.check()
        self.git("config", "core.sparseCheckout", "false")
        self.git("update-index", "--assume-unchanged", self.plan)
        with self.assertRaises(CheckError):
            self.check()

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
        scope = self.run_cli(adapter, "--state", state_ref, "--phase", "scope-plan",
                             "--implementation-plan", self.plan, "--planned-path", self.source,
                             "--control-path", self.plan)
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
        result = self.run_cli(SCRIPT, *args)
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

    def test_index_only_control_change_blocks(self):
        # Historical name: index membership alone no longer blocks. Only a
        # worktree identity change does (REQ-001, DEC-001).
        checked = self.kgf_accept("index-only control scope", self.check)
        self.ws.write(self.plan, "# staged replacement\n")
        self.git("add", "--", self.plan)
        self.ws.write(self.plan, "# initial\n")
        self.kgf_accept("index-only control verification", verify_scope_controls, self.root, checked)
        self.kgf_accept("index-only control recheck", self.check)
        self.ws.write(self.plan, "# changed worktree bytes\n")
        with self.assertRaises(CheckError) as caught:
            verify_scope_controls(self.root, checked)
        self.assertEqual(caught.exception.path, self.plan)

    def test_kgf_untracked_control_content_identity_and_later_mutation(self):
        """VP-001: identical worktree bytes/mode are accepted regardless of tracking."""
        plan = ".agents/plans/b02/untracked-control.md"
        self.ws.write(plan, "# draft control\n")
        artifacts = dict(self.artifacts, implementation_plan=plan)
        checked = self.kgf_accept("untracked control scope", make_scope_check, self.root, self.workflow,
                                  plan, "a" * 64, [self.source], artifacts, [plan])
        control = checked["controls"][plan]
        self.assertEqual(control["kind"], "worktree_plan")
        self.assertIsNone(control["index_entry"])
        self.assertEqual(control["entry"]["sha256"], sha256((self.root / plan).read_bytes()))
        self.assertIsInstance(control["entry"]["mode"], int)
        ref, digest = self.pin(checked)
        self.assertEqual(self.kgf_accept("untracked control read", read_scope_check, self.root,
                                         self.workflow, ref, digest), checked)
        self.kgf_accept("untracked control verification", verify_scope_controls, self.root, checked)
        # Index membership alone is not identity.
        self.git("add", "--", plan)
        self.kgf_accept("staged control verification", verify_scope_controls, self.root, checked)
        self.git("reset", "-q", "HEAD", "--", plan)
        self.kgf_accept("unstaged control verification", verify_scope_controls, self.root, checked)
        # A later worktree change is refused and names the control path.
        self.ws.write(plan, "# changed content\n")
        with self.assertRaises(CheckError) as caught:
            verify_scope_controls(self.root, checked)
        self.assertEqual(caught.exception.path, plan)

    def test_kgf_unsafe_untracked_controls_refused(self):
        """VP-002: content identity never widens exact-path eligibility."""
        sibling = ".agents/plans/b02/unrelated.md"
        directory = ".agents/plans/b02/dir-control.md"
        non_markdown = ".agents/plans/b02/control.json"
        outside_plans = ".agents/scripts/local-control.md"
        for ref in (sibling, non_markdown, outside_plans):
            self.ws.write(ref, "# candidate\n")
        (self.root / directory).mkdir(parents=True)
        protected = ".agents/domain/index.md"
        self.ws.write(protected, "# index\n")
        candidates = (sibling, directory, non_markdown, outside_plans, protected,
                      self.spec.upper())
        for ref in candidates:
            with self.subTest(ref=ref), self.assertRaises(CheckError) as caught:
                self.check(controls=[ref])
            self.assertEqual(caught.exception.code, "scope_evidence_invalid")
        link = ".agents/plans/b02/linked-control.md"
        try:
            os.symlink(self.plan, self.root / link)
        except (OSError, NotImplementedError):
            # Unprivileged Windows cannot create file symlinks; the remaining
            # matrix still proves the safety boundary.
            pass
        else:
            with self.assertRaises(CheckError):
                self.check(controls=[link])
        # The canonical ignored-runtime exception keeps its unchanged shape.
        runtime_ref = self.folder + "diagnostic.json"
        self.save(runtime_ref, {})
        self.assertEqual(self.check(controls=[runtime_ref])["controls"][runtime_ref]["kind"],
                         "ignored_runtime")

    def test_kgf_staged_control_only_sparse_delta(self):
        """VP-003/VP-018: control index drift invents no downstream delta."""
        baseline_ref = self.folder + "kgf-baseline.json"
        self.save(baseline_ref, capture_v2_baseline(self.root))
        controls = self.check()["controls"]
        self.ws.write(self.plan, "# index-only replacement\n")
        self.git("add", "--", self.plan)
        self.ws.write(self.plan, "# initial\n")
        self.assertEqual(changed_paths_v2(self.root, baseline_ref, controls=controls), set())
        self.ws.write(self.plan, "# real unauthorized change\n")
        with self.assertRaises(CheckError):
            changed_paths_v2(self.root, baseline_ref, controls=controls)

    def test_staged_only_and_unborn_repository_block(self):
        self.ws.write(self.plan, "# staged change\n")
        self.git("add", "--", self.plan)
        self.ws.write(self.plan, "# initial\n")
        checked = self.kgf_accept("staged control scope", self.check)
        self.kgf_accept("staged control verification", verify_scope_controls, self.root, checked)
        self.ws.write(self.source, "delivery\n")
        self.git("add", "--", self.source)
        with self.assertRaises(CheckError) as caught:
            self.check()
        self.assertEqual(caught.exception.path, self.source)
        self.git("reset", "-q", "HEAD", "--", self.source)
        # A Git worktree with no commit cannot supply a baseline.
        from tempfile import TemporaryDirectory
        with TemporaryDirectory() as temp:
            root = Path(temp).resolve()
            subprocess.run(["git", "init", "-q"], cwd=root, check=True, capture_output=True)
            with self.assertRaises(CheckError):
                capture_v2_baseline(root)

    def _s4_outside_noise_is_ignored(self, path, add_noise):
        """Scope check and delta stay as they were: noise outside the approved paths is never a delivery."""
        self.kgf_accept("control scope", self.check)
        add_noise()
        def index():
            return subprocess.run(["git", "ls-files", "--stage", "--", path], cwd=self.root,
                                  check=True, capture_output=True).stdout
        def content():
            target = self.root / path
            return target.read_bytes() if target.is_file() else None
        before = index(), content()
        checked = self.kgf_accept("scope beside outside noise", self.check)
        self.kgf_accept("control verification", verify_scope_controls, self.root, checked)
        ref = self.folder + "s4-baseline.json"
        self.save(ref, self.kgf_accept("baseline capture", capture_v2_baseline, self.root))
        self.ws.write(self.source, "delivery\n")
        self.assertEqual(self.kgf_accept("delta", changed_paths_v2, self.root, ref), {self.source})
        self.assertEqual((index(), content()), before)

    def test_s4_a1a_staged_file_outside_scope_does_not_block(self):
        path = "docs/s4-staged.txt"
        def noise():
            self.ws.write(path, "committed\n")
            self.ws.commit("outside file")
            self.ws.write(path, "staged\n")
            self.git("add", "--", path)
            self.ws.write(path, "worktree\n")
        self._s4_outside_noise_is_ignored(path, noise)

    def test_s4_a1b_committed_clean_submodule_does_not_block(self):
        dependency = self.ws.outside / "dep"
        def noise():
            dependency.mkdir()
            for args in (["init", "-q"], ["-c", "user.name=s4", "-c", "user.email=s4@example.invalid",
                                          "commit", "--allow-empty", "-qm", "dep"]):
                subprocess.run(["git", *args], cwd=dependency, check=True, capture_output=True)
            self.git("-c", "protocol.file.allow=always", "submodule", "add", "-q", str(dependency), "vendor/dep")
            self.ws.commit("submodule")
        self._s4_outside_noise_is_ignored("vendor/dep", noise)

    def test_s4_a1c_index_only_gitlink_does_not_block(self):
        # Unchanged, the gitlink is noise; a regular file taking its path after the baseline is a change.
        for committed in (False, True):
            for directory in (False, True):
                with self.subTest(committed=committed, directory=directory):
                    self.setUp()
                    path = self.root / "vendor/other"
                    def noise():
                        head = subprocess.run(["git", "rev-parse", "HEAD"], cwd=self.root, check=True,
                                              capture_output=True, text=True).stdout.strip()
                        (path if directory else path.parent).mkdir(parents=True)
                        self.git("update-index", "--add", "--cacheinfo", f"160000,{head},vendor/other")
                        if committed:
                            self.git("commit", "-qm", "gitlink")
                    self._s4_outside_noise_is_ignored("vendor/other", noise)
                    if directory:
                        path.rmdir()
                    path.write_text("not a submodule\n", encoding="utf-8")
                    self.assertEqual(changed_paths_v2(self.root, self.folder + "s4-baseline.json"),
                                     {self.source, "vendor/other"})

    def test_s4_untracked_link_outside_scope_is_recorded_without_reading_its_target(self):
        for kind in ("directory link", "file symlink"):
            with self.subTest(kind):
                self.setUp()
                targets = [self.ws.outside / name for name in ("s4-first", "s4-second")]
                for target in targets:
                    target.mkdir()
                    (target / "data.txt").write_text(target.name + "\n", encoding="utf-8")
                link = "docs/s4-link"
                (self.root / "docs").mkdir(exist_ok=True)
                if kind == "directory link":
                    self.link(targets[0], self.root / link)
                    inside, remove = link + "/data.txt", os.rmdir if os.name == "nt" else os.unlink
                else:
                    targets = [target / "data.txt" for target in targets]
                    try:
                        os.symlink(targets[0], self.root / link)
                    except (OSError, NotImplementedError) as exc:
                        self.skipTest(f"file symlinks unavailable: {exc}")
                    inside, remove = link, os.unlink
                # Negative control: inside the approved paths a link is still refused.
                with self.assertRaises(CheckError):
                    self.check(paths=[inside])
                ref = self.folder + "s4-link-baseline.json"
                self.save(ref, self.kgf_accept("baseline beside an outside link", capture_v2_baseline, self.root))
                delta = lambda: self.kgf_accept("delta beside an outside link", changed_paths_v2, self.root, ref)
                self.assertEqual(delta(), set())
                data = targets[0] / "data.txt" if targets[0].is_dir() else targets[0]
                data.write_text("bytes outside the checkout changed\n", encoding="utf-8")
                self.assertEqual(delta(), set(), "the link target must not be read")
                remove(self.root / link)
                if kind == "directory link":
                    self.link(targets[1], self.root / link)
                else:
                    os.symlink(targets[1], self.root / link)
                changed = delta()
                self.assertTrue(changed, "a retargeted link must show in the whole-tree delta")
                self.assertTrue(all(p == link or p.startswith(link + "/") for p in changed), changed)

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
