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

    def s_rollout_workspace(self, name):
        root = self.linked_worktree(name)
        (root / ".agents/orchestration/runtime").mkdir(parents=True, exist_ok=True)
        return root

    def s_rollout_control(self, root, mode="default", writer=True):
        control = root / ".agents/orchestration/runtime/.s-rollout.local"
        temporary = control.with_suffix(".tmp")
        temporary.write_bytes(canonical_bytes({"writer_enabled": writer, "mode": mode}))
        temporary.replace(control)
        return control

    def s_rollout_state(self, root, workflow, name="wf_feature_development", explicit=False):
        state = self.template(name)
        state["workflow_id"] = workflow
        if explicit:
            state["execution"]["project_knowledge"] = fragment(None, profile=self.S_PROFILE)
        ref = f".agents/orchestration/runtime/{workflow}.json"
        path = root / ref
        path.write_bytes(canonical_bytes(state))
        return ref, hashlib.sha256(path.read_bytes()).hexdigest()

    def s_rollout_cli(self, root, ref, phase, *args):
        if phase == "bootstrap-publish":
            self.assertEqual(args, ("--expected-state-sha256", args[1]))
            return publish_checked(root, ref, args[1])
        result = subprocess.run(
            [sys.executable, str(SCRIPTS / "knowledge_runtime.py"), "--root", str(root),
             "--state", ref, "--phase", phase, *args],
            capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        return json.loads(result.stdout)

    def s_rollout_s(self, root, ref):
        state = json.loads((root / ref).read_bytes())
        knowledge = state["execution"]["project_knowledge"]
        self.assertEqual(knowledge.get("contract_profile"), self.S_PROFILE,
                         "local default must enroll fresh delivery as S")
        retry = knowledge["retry_policy_ref"]
        raw = (root / retry["ref"]).read_bytes()
        self.assertEqual(hashlib.sha256(raw).hexdigest(), retry["sha256"])
        self.assertEqual(raw, canonical_bytes(knowledge["retry_policy"]))
        return state, knowledge, raw

    def s_rollout_put(self, root, workflow, name, value):
        ref = f".agents/orchestration/runtime/{workflow}-evidence/{name}"
        raw = canonical_bytes(value)
        (root / ref).write_bytes(raw)
        return {"ref": ref, "sha256": hashlib.sha256(raw).hexdigest()}

    def s_rollout_live_update(self, root, ref, mutate):
        import copy
        state = json.loads((root / ref).read_bytes())
        workflow = state["workflow_id"]
        candidate = copy.deepcopy(state)
        mutate(candidate)
        pointer = self.s_rollout_put(root, workflow, "ordinary-candidate.json", candidate)
        expected = hashlib.sha256((root / ref).read_bytes()).hexdigest()
        result = transition_publish(root, ref, expected, {"candidate": pointer}, update=True)
        self.assertEqual(result["outcome"], "ordinary_updated")
        return json.loads((root / ref).read_bytes())

    def test_s_rollout_default_preview_and_checked_cli_publication(self):
        for index, name in enumerate(("wf_feature_development", "wf_bug_resolving", "wf_quick_update")):
            retry_rules = None
            for intent in ("absent", "fragment", "explicit"):
                with self.subTest(workflow=name, intent=intent):
                    root = self.s_rollout_workspace(f"default-{index}-{intent}")
                    self.s_rollout_control(root)
                    ref, digest = self.s_rollout_state(root, f"default-{index}-{intent}", name,
                                                      explicit=intent == "explicit")
                    if intent == "absent":
                        state = json.loads((root / ref).read_bytes())
                        state["execution"].pop("project_knowledge", None)
                        (root / ref).write_bytes(canonical_bytes(state))
                        digest = hashlib.sha256((root / ref).read_bytes()).hexdigest()
                    before = {p.relative_to(root): p.read_bytes()
                              for p in (root / ".agents/orchestration/runtime").rglob("*") if p.is_file()}
                    preview = self.s_rollout_cli(root, ref, "bootstrap")
                    self.assertEqual(preview["project_knowledge"].get("contract_profile"), self.S_PROFILE)
                    self.assertFalse(preview["transition_authorized"])
                    self.assertEqual(before, {p.relative_to(root): p.read_bytes()
                                              for p in (root / ".agents/orchestration/runtime").rglob("*") if p.is_file()})
                    published = self.s_rollout_cli(root, ref, "bootstrap-publish",
                                                   "--expected-state-sha256", digest)
                    state, knowledge, _ = self.s_rollout_s(root, ref)
                    rules = {key: knowledge["retry_policy"][key] for key in
                             ("defaults", "workflow_overrides", "role_overrides", "effective")}
                    if retry_rules is None:
                        retry_rules = rules
                    self.assertEqual(rules, retry_rules, "retry rules must not depend on enrollment intent")
                    self.assertEqual(knowledge, preview["project_knowledge"])
                    self.assertEqual(knowledge, published["project_knowledge"])
                    self.assertEqual(state["history"], [])
                    self.assertFalse(published["transition_authorized"])
                    policy = knowledge["policy"]
                    self.assertEqual(hashlib.sha256((root / policy["ref"]).read_bytes()).hexdigest(),
                                     policy["sha256"])

    def test_s_rollout_control_modes_and_unsafe_inputs_refuse_without_fallback(self):
        from unittest.mock import patch
        from contextlib import ExitStack
        from types import SimpleNamespace
        import stat
        import check_knowledge_targets as targets
        from workflow_definition import s_rollout
        default_control = b'{"writer_enabled":true,"mode":"default"}'
        root = self.s_rollout_workspace("maximum-control")
        control = self.s_rollout_control(root)
        control.write_bytes(default_control.ljust(1024))
        self.assertEqual(s_rollout(root).mode, "default")
        faults = {
            "malformed": b"{", "duplicate": b'{"writer_enabled":true,"mode":"default","mode":"closed"}',
            "unknown": b'{"writer_enabled":true,"mode":"default","extra":1}',
            "missing": b'{"mode":"default"}', "nonboolean": b'{"writer_enabled":1,"mode":"default"}',
            "case": b'{"writer_enabled":true,"mode":"Default"}',
            "false-default": b'{"writer_enabled":false,"mode":"default"}',
            "false-closed": b'{"writer_enabled":false,"mode":"closed"}',
            "nan": b'{"writer_enabled":NaN,"mode":"default"}',
            "oversized": default_control.ljust(1025),
        }
        for label in (*faults, "directory", "hardlink", "tracked", "tracked-alternate-index",
                      "nonignored", "inactive", "harness",
                      "unreadable", "symlink", "reparse", "unsafe-ancestor"):
            for explicit in (False, True):
                with self.subTest(fault=label, explicit=explicit):
                    root = self.s_rollout_workspace(f"unsafe-{label}-{explicit}")
                    control = self.s_rollout_control(root)
                    if label in faults:
                        control.write_bytes(faults[label])
                    elif label == "directory":
                        control.unlink()
                        control.mkdir()
                    elif label == "hardlink":
                        os.link(control, control.with_suffix(".alias"))
                    elif label in ("tracked", "tracked-alternate-index"):
                        subprocess.run(["git", "-C", str(root), "add", "-f",
                                        ".agents/orchestration/runtime/.s-rollout.local"], check=True)
                        if label == "tracked-alternate-index":
                            alternate_env = {"GIT_INDEX_FILE": str(root / "alternate.index")}
                            subprocess.run(["git", "-C", str(root), "read-tree", "--empty"],
                                           env={**os.environ, **alternate_env}, check=True)
                    elif label == "nonignored":
                        (self.root / ".git/info/exclude").write_text("", encoding="utf-8")
                    ref, digest = self.s_rollout_state(root, "unsafe", explicit=explicit)
                    before = (root / ref).read_bytes()
                    try:
                        with ExitStack() as stack:
                            if label == "tracked-alternate-index":
                                stack.enter_context(patch.dict(os.environ, alternate_env))
                                with self.assertRaisesRegex(ValueError, "must be ignored and untracked"):
                                    s_rollout(root)
                            if label == "inactive":
                                stack.enter_context(patch("workflow_definition.CURRENT_DEFINITION_VERSION", 5))
                            if label == "harness":
                                stack.enter_context(patch("workflow_definition.HARNESS_ENROLLMENT_ENABLED", True))
                            if label in ("symlink", "reparse", "unsafe-ancestor"):
                                safe_path = targets.optional_regular_path
                                original_lstat = Path.lstat
                                unsafe_path = control.parent if label == "unsafe-ancestor" else control

                                def inspect(path, *args, **kwargs):
                                    entry = original_lstat(path, *args, **kwargs)
                                    if path == unsafe_path:
                                        return SimpleNamespace(
                                            st_mode=stat.S_IFLNK if label != "reparse" else entry.st_mode,
                                            st_file_attributes=0x400 if label == "reparse" else 0)
                                    return entry

                                def inspect_control(base, relative):
                                    if relative == ".agents/orchestration/runtime/.s-rollout.local":
                                        with patch.object(Path, "lstat", inspect):
                                            return safe_path(base, relative)
                                    return safe_path(base, relative)

                                stack.enter_context(patch.object(targets, "optional_regular_path", inspect_control))
                            if label == "unreadable":
                                original_open = Path.open

                                def read_control(path, *args, **kwargs):
                                    if path == control:
                                        raise PermissionError("fixture unreadable local control")
                                    return original_open(path, *args, **kwargs)

                                stack.enter_context(patch.object(Path, "open", read_control))
                            for operation_name, operation in (
                                    ("preview", lambda: propose(root, ref, json.loads(before))),
                                    ("publish", lambda: publish_checked(root, ref, digest))):
                                with self.subTest(operation=operation_name):
                                    refusal = (self.assertRaisesRegex(ValueError, "exceeds 1 KiB")
                                               if label == "oversized" else
                                               self.assertRaises((CheckError, ValueError, OSError)))
                                    with refusal as raised:
                                        operation()
                                    if label == "nan":
                                        self.assertIsInstance(raised.exception, CheckError)
                                        self.assertEqual(raised.exception.code, "s_rollout_invalid")
                        self.assertEqual((root / ref).read_bytes(), before)
                        evidence = root / ".agents/orchestration/runtime/unsafe-evidence"
                        self.assertTrue(all(p.name.startswith("core-publication-rejected-")
                                            for p in evidence.glob("*")),
                                        "refusal must not publish policy, retry or advisor evidence")
                    finally:
                        (self.root / ".git/info/exclude").write_text(
                            ".agents/orchestration/runtime/\n", encoding="utf-8")
        for index, (mode, writer, explicit, expected) in enumerate((
                (None, False, False, None), (None, False, True, "refuse"),
                ("opt_in", False, False, None), ("opt_in", False, True, "refuse"),
                ("opt_in", True, False, None), ("opt_in", True, True, self.S_PROFILE))):
            with self.subTest(mode=mode, writer=writer, explicit=explicit):
                root = self.s_rollout_workspace(f"opt-in-{index}")
                if mode is not None:
                    self.s_rollout_control(root, mode, writer)
                ref, digest = self.s_rollout_state(root, "opt-in", explicit=explicit)
                if expected == "refuse":
                    before = (root / ref).read_bytes()
                    with self.assertRaises((CheckError, ValueError)):
                        publish_checked(root, ref, digest)
                    self.assertEqual((root / ref).read_bytes(), before)
                    evidence = root / ".agents/orchestration/runtime/opt-in-evidence"
                    self.assertTrue(all(p.name.startswith("core-publication-rejected-")
                                        for p in evidence.glob("*")))
                else:
                    result = self.s_rollout_cli(root, ref, "bootstrap-publish",
                                               "--expected-state-sha256", digest)
                    self.assertEqual(result["project_knowledge"].get("contract_profile"), expected)

    def test_s_rollout_closed_preserves_pins_and_live_writer(self):
        root = self.s_rollout_workspace("drain")
        ordinary_ref, ordinary_sha = self.s_rollout_state(root, "ordinary")
        ordinary = publish_checked(root, ordinary_ref, ordinary_sha)["project_knowledge"]
        ordinary_raw = (root / ordinary_ref).read_bytes()
        control = self.s_rollout_control(root)
        ref, digest = self.s_rollout_state(root, "drain")
        self.s_rollout_cli(root, ref, "bootstrap-publish", "--expected-state-sha256", digest)
        state, knowledge, retry = self.s_rollout_s(root, ref)
        self.assertEqual(publish_checked(root, ordinary_ref,
                         hashlib.sha256(ordinary_raw).hexdigest())["project_knowledge"], ordinary)
        self.assertEqual((root / ordinary_ref).read_bytes(), ordinary_raw)
        original = (root / ref).read_bytes()
        self.s_rollout_control(root, "closed")
        closed = control.read_bytes()
        replay = publish_checked(root, ref, hashlib.sha256(original).hexdigest())
        self.assertEqual(replay["project_knowledge"], knowledge)
        self.assertEqual((root / ref).read_bytes(), original)
        updated = self.s_rollout_live_update(root, ref,
                    lambda candidate: candidate["metadata"]["additional_context"]["notes"].append("draining"))
        self.assertIn("draining", updated["metadata"]["additional_context"]["notes"])
        self.assertEqual(updated["execution"]["project_knowledge"], knowledge)
        self.assertEqual((root / knowledge["retry_policy_ref"]["ref"]).read_bytes(), retry)
        self.assertEqual(control.read_bytes(), closed)
        fresh_ref, fresh_sha = self.s_rollout_state(root, "closed-explicit", explicit=True)
        with self.assertRaises((CheckError, ValueError)):
            publish_checked(root, fresh_ref, fresh_sha)
        clean_ref, clean_sha = self.s_rollout_state(root, "closed-ordinary")
        self.assertNotIn("contract_profile",
                         publish_checked(root, clean_ref, clean_sha)["project_knowledge"])

    def test_s_rollout_partial_retry_evidence_vetoes_same_id_after_close(self):
        from unittest.mock import patch
        root = self.s_rollout_workspace("partial")
        self.s_rollout_control(root)
        ref, digest = self.s_rollout_state(root, "partial")
        before = (root / ref).read_bytes()
        with patch("knowledge_bootstrap.replace_locked", side_effect=OSError("fixture interruption before CAS")):
            with self.assertRaisesRegex(OSError, "fixture interruption"):
                publish_checked(root, ref, digest)
        retry_path = root / ".agents/orchestration/runtime/partial-evidence/core-retry-policy.json"
        self.assertTrue(retry_path.is_file(), "interrupted default S must retain retry evidence")
        retry = retry_path.read_bytes()
        policy_path = retry_path.with_name("knowledge-policy.json")
        policy = policy_path.read_bytes()
        self.assertEqual((root / ref).read_bytes(), before)
        self.s_rollout_control(root, "closed")
        with self.assertRaisesRegex(CheckError, "(?i)retained retry policy"):
            publish_checked(root, ref, digest)
        self.assertEqual((root / ref).read_bytes(), before)
        self.assertEqual(retry_path.read_bytes(), retry)
        self.assertEqual(policy_path.read_bytes(), policy)
        other_ref, other_sha = self.s_rollout_state(root, "distinct")
        self.assertNotIn("contract_profile", publish_checked(root, other_ref, other_sha)["project_knowledge"])

    def test_s_rollout_checked_retry_admission_and_control_drift(self):
        from unittest.mock import patch
        from knowledge_operations import OperationError
        from test_runtime_state_publication import submit_request
        import knowledge_bootstrap as bootstrap
        import check_knowledge_targets as targets
        for fault in ("tracked-retry", "early-drift", "late-drift"):
            with self.subTest(fault=fault):
                root = self.s_rollout_workspace(fault)
                self.s_rollout_control(root)
                ref, digest = self.s_rollout_state(root, "race")
                before = (root / ref).read_bytes()
                retry_ref = ".agents/orchestration/runtime/race-evidence/core-retry-policy.json"
                retry_path = root / retry_ref
                if fault == "tracked-retry":
                    preview = bootstrap.propose(root, ref, json.loads(before))
                    retry_raw = canonical_bytes(preview["project_knowledge"]["retry_policy"])
                    retry_path.parent.mkdir()
                    retry_path.write_bytes(retry_raw)
                    subprocess.run(["git", "-C", str(root), "add", "-f", retry_ref], check=True)
                ignored = targets.ignored_runtime_ref
                temporary = bootstrap._temporary
                retained = {}

                def admission(*args, **kwargs):
                    result = ignored(*args, **kwargs)
                    if fault == "early-drift" and args[2].endswith("knowledge-policy.json"):
                        self.s_rollout_control(root, "closed")
                    return result

                def stage(parent, data):
                    if fault == "late-drift" and parent == (root / ref).parent and retry_path.exists():
                        retained["retry"] = retry_path.read_bytes()
                        retained["policy"] = retry_path.with_name("knowledge-policy.json").read_bytes()
                        self.s_rollout_control(root, "closed")
                    return temporary(parent, data)

                with patch.object(targets, "ignored_runtime_ref", side_effect=admission), \
                     patch.object(bootstrap, "_temporary", side_effect=stage):
                    if fault == "tracked-retry":
                        with self.assertRaisesRegex(
                                OperationError, "Runtime evidence must be ignored and untracked") as refusal:
                            submit_request(root, "race", digest, "race:tracked-retry",
                                           "bootstrap-publish", {})
                        self.assertEqual(refusal.exception.code, "scope_evidence_invalid")
                        self.assertEqual(refusal.exception.__cause__.path, retry_ref)
                    else:
                        with self.assertRaises(OperationError):
                            submit_request(root, "race", digest, f"race:{fault}",
                                           "bootstrap-publish", {})
                self.assertEqual((root / ref).read_bytes(), before)
                policy = retry_path.with_name("knowledge-policy.json")
                if fault == "late-drift":
                    self.assertTrue(retry_path.is_file(), "late refusal must preserve genuine S retry bytes")
                    self.assertEqual(json.loads(retry_path.read_bytes())["workflow_id"], "race")
                    self.assertEqual(retry_path.read_bytes(), retained["retry"])
                    self.assertEqual(policy.read_bytes(), retained["policy"])
                else:
                    self.assertFalse(policy.exists())
                    if fault == "tracked-retry":
                        self.assertEqual(retry_path.read_bytes(), retry_raw)
                    else:
                        self.assertFalse(retry_path.exists())

    def test_s_rollout_blocked_workflow_does_not_close_default(self):
        from knowledge_transition import build_decision
        root = self.s_rollout_workspace("blocked")
        control = self.s_rollout_control(root)
        control_raw = control.read_bytes()
        ref, digest = self.s_rollout_state(root, "blocked")
        self.s_rollout_cli(root, ref, "bootstrap-publish", "--expected-state-sha256", digest)
        _, knowledge, retry = self.s_rollout_s(root, ref)
        blocker = {"reason": "fixture service unavailable", "resume_target": "REQUIREMENT_ANALYSIS"}
        state = self.s_rollout_live_update(root, ref,
                    lambda candidate: candidate["execution"].update(blocker=blocker))
        decision = build_decision(root, state, "blocked", "BLOCKED",
                    {"rationale": "fixture-local operational blocker", "evidence": [knowledge["policy"]]})
        pointer = self.s_rollout_put(root, "blocked", "blocked-decision.json", decision)
        result = transition_publish(root, ref, hashlib.sha256((root / ref).read_bytes()).hexdigest(),
                                    {"event": "blocked", "target": "BLOCKED", "decision": pointer})
        self.assertEqual(result["current_state"], "BLOCKED")
        saved = json.loads((root / ref).read_bytes())
        blocked_knowledge = saved["execution"]["project_knowledge"]
        for key in ("contract_profile", "policy", "retry_policy", "retry_policy_ref"):
            self.assertEqual(blocked_knowledge[key], knowledge[key])
        self.assertEqual((root / knowledge["retry_policy_ref"]["ref"]).read_bytes(), retry)
        self.assertEqual(control.read_bytes(), control_raw)
        other_ref, _ = self.s_rollout_state(root, "after-blocked")
        preview = self.s_rollout_cli(root, other_ref, "bootstrap")
        self.assertEqual(preview["project_knowledge"].get("contract_profile"), self.S_PROFILE)
        self.assertFalse(preview["transition_authorized"])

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
        self.assertEqual(ledger["mode"], "observe")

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

    RETIRED_PROFILES = ("knowledge-core/b1-v1", "knowledge-core/b2-v1", "knowledge-core/b3-v1",
                        "knowledge-core/b4-v1", "knowledge-core/flex-v1")
    UNSUPPORTED = "Unsupported explicit core contract profile"

    def retired_profile_rows(self):
        """Labelled explicit identities: each retired pin and an arbitrary unknown, bare and with its historical fields."""
        rows = {}
        for profile in self.RETIRED_PROFILES + ("knowledge-core/unknown",):
            rows[profile + " bare"] = {"contract_profile": profile}
        rows["b3 with retry pin"] = {"contract_profile": "knowledge-core/b3-v1", "retry_policy": {}}
        rows["b4 populated window"] = {"contract_profile": "knowledge-core/b4-v1", "retry_policy": {},
                                       "plan_control_window": {"ref": "w", "sha256": "a" * 64}}
        rows["flex-v1 open record"] = {"contract_profile": "knowledge-core/flex-v1",
                                       "tester_open": {"ref": "o", "sha256": "a" * 64}}
        return rows

    def test_retired_profile_python_reader_rejects_every_retired_pin_like_an_unknown(self):
        import workflow_definition as wd
        for label, extra in self.retired_profile_rows().items():
            with self.subTest(retired_profile=label):
                with self.assertRaisesRegex(ValueError, self.UNSUPPORTED):
                    wd.core_contract_profile({**fragment(None), **extra})

    def test_retired_profile_publication_refuses_every_pin_without_changing_state(self):
        from unittest.mock import patch
        for label, extra in self.retired_profile_rows().items():
            with self.subTest(retired_profile=label):
                self.state["execution"]["project_knowledge"] = {**fragment(None), **extra}
                self.persist()
                original = self.path.read_bytes()
                with patch("workflow_definition.S_PROFILE_WRITER_ENABLED", True):
                    with self.assertRaises((CheckError, ValueError)) as refusal:
                        publish(self.root, self.ref, self.digest())
                self.assertRegex(str(refusal.exception), self.UNSUPPORTED)
                self.assertEqual(self.path.read_bytes(), original)

    def test_retired_profile_schema_permits_only_the_surviving_explicit_pins(self):
        schema = json.loads((ROOT / ".agents/orchestration/runtime-state.common.schema.json").read_text(encoding="utf-8"))
        enums = []
        def walk(node):
            if isinstance(node, dict):
                if "contract_profile" in node and isinstance(node["contract_profile"], dict) and "enum" in node["contract_profile"]:
                    enums.append(node["contract_profile"]["enum"])
                for value in node.values():
                    walk(value)
            elif isinstance(node, list):
                for value in node:
                    walk(value)
        walk(schema)
        self.assertEqual(len(enums), 1, enums)
        self.assertEqual(sorted(enums[0]), ["knowledge-core/flex-v2", "knowledge-core/harness-v1"])

    def test_slice3_s_profile_has_distinct_readable_identity(self):
        import workflow_definition as wd

        profile = "knowledge-core/flex-v2"
        try:
            actual = wd.core_contract_profile({"contract_profile": profile})
        except ValueError as exc:
            self.fail("approved flex-v2 profile cannot be read: " + str(exc))
        self.assertEqual(actual, profile)
        self.assertFalse(wd.harness_profile({"contract_profile": profile}))

    def test_slice3_isolated_s_bootstrap_pins_and_replays_after_config_drift(self):
        from unittest.mock import patch

        self.state["execution"]["project_knowledge"] = fragment(
            None, profile="knowledge-core/flex-v2"
        )
        self.persist()
        original = self.path.read_bytes()
        with self.assertRaises(CheckError):
            publish(self.root, self.ref, self.digest())
        self.assertEqual(self.path.read_bytes(), original)

        with patch("workflow_definition.S_PROFILE_WRITER_ENABLED", True):
            result = publish(self.root, self.ref, self.digest())
        knowledge = result["project_knowledge"]
        self.assertEqual(knowledge["contract_profile"], "knowledge-core/flex-v2")
        pin = self.root / knowledge["retry_policy_ref"]["ref"]
        pin_bytes = pin.read_bytes()
        state_bytes = self.path.read_bytes()
        config = self.root / ".agents/orchestration/orchestration.config.json"
        config.write_text("{}", encoding="utf-8")
        replay = publish(self.root, self.ref, self.digest())
        self.assertEqual(replay["project_knowledge"], knowledge)
        self.assertEqual(pin.read_bytes(), pin_bytes)
        self.assertEqual(self.path.read_bytes(), state_bytes)

    S_PROFILE = "knowledge-core/flex-v2"
    S_DEFAULTS = {
        "max_root_rounds": 5, "root_checkpoint": 3, "max_no_progress_rounds": 2, "min_open_roots": 2,
        "max_recovery_dispatches_per_workflow": 15, "max_delivery_corrections": 5,
        "max_task_retries": 1, "max_infrastructure_retries": 2, "max_no_start_recoveries": 1,
        "max_execution_attempts": 7, "max_dispatches_per_slot": 10,
    }

    def s_config(self, *, defaults=None, workflow=None, raw=None):
        """Write the sole retry-policy input into this fixture's private config copy."""
        body = {"retry_policy": {"defaults": dict(self.S_DEFAULTS if defaults is None else defaults),
                                 "workflows": {"wf_feature_development": workflow or {"limits": {}, "roles": {}}}}}
        path = self.root / ".agents/orchestration/orchestration.config.json"
        path.write_text(raw if raw is not None else json.dumps(body), encoding="utf-8")
        return path

    def s_state(self, workflow_id, *, profile=S_PROFILE):
        """Persist one pristine S-intent workflow state and return (ref, digest)."""
        state = self.template("wf_feature_development")
        state["workflow_id"] = workflow_id
        state["execution"]["project_knowledge"] = fragment(None, profile=profile)
        ref = f".agents/orchestration/runtime/{workflow_id}.json"
        target = self.root / ref
        target.write_bytes(canonical_bytes(state))
        return ref, hashlib.sha256(target.read_bytes()).hexdigest()

    def test_slice3_vp001_default_limits_tightening_pins_and_new_workflow_reads_new_config(self):
        """VP-001: S defaults and a valid tightening are pinned per workflow; drift never changes a pin."""
        from unittest.mock import patch
        from knowledge_retry_policy import limits, pinned_policy

        tight = {"limits": {"max_delivery_corrections": 4, "max_execution_attempts": 6, "max_dispatches_per_slot": 9},
                 "roles": {"tester": {"max_delivery_corrections": 3, "max_execution_attempts": 5,
                                      "max_dispatches_per_slot": 8}}}
        order = ("max_root_rounds", "root_checkpoint", "max_no_progress_rounds", "min_open_roots",
                 "max_recovery_dispatches_per_workflow", "max_delivery_corrections", "max_task_retries",
                 "max_infrastructure_retries", "max_no_start_recoveries", "max_execution_attempts",
                 "max_dispatches_per_slot")
        self.assertEqual([self.S_DEFAULTS[key] for key in order], [5, 3, 2, 2, 15, 5, 1, 2, 1, 7, 10])
        with patch("workflow_definition.S_PROFILE_WRITER_ENABLED", True):
            # Shipped default configuration: the effective limits are exactly the approved S defaults.
            shipped = json.loads((ROOT / ".agents/orchestration/orchestration.config.json").read_text(encoding="utf-8"))
            self.assertEqual(shipped["retry_policy"]["defaults"], self.S_DEFAULTS)
            ref_a, digest_a = self.s_state("wf-s-default")
            default = publish(self.root, ref_a, digest_a)["project_knowledge"]
            default_policy = pinned_policy(self.root, default, "wf-s-default", workflow_name="wf_feature_development")
            self.assertEqual([default_policy["effective"][key] for key in order], [5, 3, 2, 2, 15, 5, 1, 2, 1, 7, 10])
            self.assertEqual(default_policy["workflow_overrides"], {})
            self.assertEqual(limits(default_policy, "tester"), default_policy["effective"])
            # Tightened configuration affects only the workflow pinned after the edit.
            self.s_config(workflow=tight)
            ref_b, digest_b = self.s_state("wf-s-tight")
            tightened = publish(self.root, ref_b, digest_b)["project_knowledge"]
            tight_policy = pinned_policy(self.root, tightened, "wf-s-tight", workflow_name="wf_feature_development")
            effective = tight_policy["effective"]
            self.assertEqual((effective["max_delivery_corrections"], effective["max_execution_attempts"],
                              effective["max_dispatches_per_slot"]), (4, 6, 9))
            self.assertEqual((effective["max_task_retries"], effective["max_infrastructure_retries"],
                              effective["max_no_start_recoveries"]), (1, 2, 1))
            role = limits(tight_policy, "tester")
            self.assertEqual((role["max_delivery_corrections"], role["max_execution_attempts"],
                              role["max_dispatches_per_slot"]), (3, 5, 8))
            self.assertEqual(limits(tight_policy, "implementer"), effective)
            self.assertNotEqual(tightened["retry_policy_ref"]["sha256"], default["retry_policy_ref"]["sha256"])
            # Drift: the config is no longer an input after the pin; both pins replay byte-identically.
            snapshots = {name: (self.root / value["retry_policy_ref"]["ref"]).read_bytes()
                         for name, value in (("default", default), ("tight", tightened))}
            states = {ref: (self.root / ref).read_bytes() for ref in (ref_a, ref_b)}
            self.s_config(defaults={**self.S_DEFAULTS, "max_execution_attempts": 9, "max_dispatches_per_slot": 12},
                          workflow={"limits": {}, "roles": {}})
            self.assertEqual(publish(self.root, ref_a, hashlib.sha256(states[ref_a]).hexdigest())["project_knowledge"], default)
            self.assertEqual(publish(self.root, ref_b, hashlib.sha256(states[ref_b]).hexdigest())["project_knowledge"], tightened)
            for name, value in (("default", default), ("tight", tightened)):
                self.assertEqual((self.root / value["retry_policy_ref"]["ref"]).read_bytes(), snapshots[name])
            for ref, raw in states.items():
                self.assertEqual((self.root / ref).read_bytes(), raw)
            # A different workflow started after the drift reads the new sole input.
            ref_c, digest_c = self.s_state("wf-s-drifted")
            drifted = publish(self.root, ref_c, digest_c)["project_knowledge"]
            drifted_policy = pinned_policy(self.root, drifted, "wf-s-drifted", workflow_name="wf_feature_development")
            self.assertEqual((drifted_policy["effective"]["max_execution_attempts"],
                              drifted_policy["effective"]["max_dispatches_per_slot"]), (9, 12))

    def test_slice3_vp001_unsafe_or_ambiguous_configuration_is_refused_with_unchanged_bytes(self):
        """VP-001: unsafe capacity, role widening, bools, unknown keys, duplicates and incomplete defaults fail closed."""
        from unittest.mock import patch

        valid = {"max_delivery_corrections": 4, "max_execution_attempts": 6, "max_dispatches_per_slot": 9}
        cases = {
            "E one lower": {"workflow": {"limits": {**valid, "max_execution_attempts": 5}, "roles": {}}},
            "D one lower": {"workflow": {"limits": {**valid, "max_dispatches_per_slot": 8}, "roles": {}}},
            "role widening": {"workflow": {"limits": valid, "roles": {"tester": {"max_delivery_corrections": 5}}}},
            "role E too low": {"workflow": {"limits": valid, "roles": {"tester": {
                "max_delivery_corrections": 3, "max_execution_attempts": 4, "max_dispatches_per_slot": 8}}}},
            "bool limit": {"workflow": {"limits": {"max_delivery_corrections": True}, "roles": {}}},
            "unknown key": {"workflow": {"limits": {"max_unknown": 1}, "roles": {}}},
            "growth above default": {"workflow": {"limits": {"max_root_rounds": 6}, "roles": {}}},
            "checkpoint above cap": {"workflow": {"limits": {"max_root_rounds": 2}, "roles": {}}},
            "min open override": {"workflow": {"limits": {"min_open_roots": 2}, "roles": {}}},
            "unknown role": {"workflow": {"limits": {}, "roles": {"auditor": {"max_task_retries": 0}}}},
            "duplicate key": {"raw": '{"retry_policy":{"defaults":{"max_root_rounds":5,"max_root_rounds":4},"workflows":{}}}'},
            "old-only file": {"raw": '{"retry_policy":{"workflows":{}}}'},
            "incomplete defaults": {"defaults": {key: value for key, value in self.S_DEFAULTS.items()
                                                 if key != "max_no_start_recoveries"}},
            "incoherent defaults": {"defaults": {**self.S_DEFAULTS, "max_execution_attempts": 6}},
        }
        for label, config in cases.items():
            with self.subTest(label=label):
                self.s_config(**config)
                workflow_id = "wf-" + re.sub(r"[^a-z]+", "-", label)
                ref, digest = self.s_state(workflow_id)
                original = (self.root / ref).read_bytes()
                evidence = self.root / f".agents/orchestration/runtime/{workflow_id}-evidence"
                with patch("workflow_definition.S_PROFILE_WRITER_ENABLED", True):
                    with self.assertRaises(CheckError) as refusal:
                        publish(self.root, ref, digest)
                self.assertEqual(refusal.exception.code, "core_retry_policy_invalid", label)
                self.assertEqual((self.root / ref).read_bytes(), original)
                self.assertFalse((evidence / "core-retry-policy.json").exists(), label)

    def test_slice3_vp001_other_profiles_keep_behavior_and_s_rejects_retrofit_mixing_and_tamper(self):
        """VP-001: old profiles ignore S-only config; S is never retrofitted, mixed or silently repinned."""
        import workflow_definition as wd
        from unittest.mock import patch
        from knowledge_retry_policy import pinned_policy

        self.s_config(raw='{"retry_policy":{"workflows":{}}}')
        # Old-only configuration: an unprofiled workflow bootstraps exactly as before (no S identity or pin).
        state = self.template("wf_feature_development")
        state["workflow_id"] = "wf-old"
        (self.root / ".agents/orchestration/runtime/wf-old.json").write_bytes(canonical_bytes(state))
        old = publish(self.root, ".agents/orchestration/runtime/wf-old.json",
                      hashlib.sha256((self.root / ".agents/orchestration/runtime/wf-old.json").read_bytes()).hexdigest())
        self.assertIsNone(old["project_knowledge"].get("contract_profile"))
        self.assertNotIn("retry_policy", old["project_knowledge"])
        # Explicit retrofit: an already bootstrapped workflow cannot be relabelled S.
        retrofit = json.loads((self.root / ".agents/orchestration/runtime/wf-old.json").read_text(encoding="utf-8"))
        retrofit["execution"]["project_knowledge"]["contract_profile"] = self.S_PROFILE
        raw = canonical_bytes(retrofit)
        (self.root / ".agents/orchestration/runtime/wf-old.json").write_bytes(raw)
        with patch("workflow_definition.S_PROFILE_WRITER_ENABLED", True):
            with self.assertRaises(CheckError):
                publish(self.root, ".agents/orchestration/runtime/wf-old.json", hashlib.sha256(raw).hexdigest())
        self.assertEqual((self.root / ".agents/orchestration/runtime/wf-old.json").read_bytes(), raw)
        # Mixed identities: S never absorbs Harness or native ownership; a wrong profile is unreadable.
        for extra in ({"worktree_identity": {}}, {"native_guard": {}}, {"native_adoption_ref": {}}):
            with self.subTest(extra=sorted(extra)):
                with self.assertRaises(ValueError):
                    wd.core_contract_profile({**fragment(None, profile=self.S_PROFILE), **extra})
        with self.assertRaisesRegex(ValueError, "Unsupported explicit core contract profile"):
            wd.core_contract_profile({"contract_profile": "knowledge-core/flex-v3"})
        self.assertTrue(wd.s_profile({"contract_profile": self.S_PROFILE}))
        # Bootstrap one S workflow with the sole valid input, then tamper with its immutable pin.
        self.s_config()
        ref, digest = self.s_state("wf-s-pin")
        with patch("workflow_definition.S_PROFILE_WRITER_ENABLED", True):
            pinned = publish(self.root, ref, digest)["project_knowledge"]
        stored = json.loads((self.root / ref).read_text(encoding="utf-8"))["execution"]["project_knowledge"]
        self.assertEqual(stored, pinned)
        # Reader mismatch: a B3 policy under the S profile identity is refused, not reinterpreted.
        wrong = {**stored, "retry_policy": {**stored["retry_policy"], "contract": "retry-policy/v1"}}
        with self.assertRaises(CheckError):
            pinned_policy(self.root, wrong, "wf-s-pin", workflow_name="wf_feature_development")
        snapshot = self.root / stored["retry_policy_ref"]["ref"]
        original = snapshot.read_bytes()
        state_bytes = (self.root / ref).read_bytes()
        snapshot.write_bytes(original.replace(b'"max_execution_attempts":7', b'"max_execution_attempts":9'))
        self.assertNotEqual(snapshot.read_bytes(), original)
        with self.assertRaises(CheckError) as tamper:
            pinned_policy(self.root, stored, "wf-s-pin", workflow_name="wf_feature_development")
        self.assertEqual(tamper.exception.code, "evidence_unusable")
        with self.assertRaises(CheckError):
            publish(self.root, ref, hashlib.sha256(state_bytes).hexdigest())
        self.assertEqual((self.root / ref).read_bytes(), state_bytes)

    def test_slice3_vp012_rollout_hold_keeps_s_creation_off_and_readers_agree(self):
        """VP-012: creation stays off by default; readers, schema and the writer gate agree on the S identity."""
        import workflow_definition as wd
        from unittest.mock import patch

        self.assertFalse(wd.S_PROFILE_WRITER_ENABLED)
        knowledge = fragment(None, profile=self.S_PROFILE)
        with self.assertRaisesRegex(ValueError, "staged"):
            wd.require_profile_writer(knowledge)
        self.assertFalse(wd.s_fresh_eligible())
        # S never mixes with Harness enrollment, even when its own switch is on.
        with patch("workflow_definition.S_PROFILE_WRITER_ENABLED", True), \
                patch("workflow_definition.HARNESS_ENROLLMENT_ENABLED", True):
            with self.assertRaisesRegex(ValueError, "cannot mix"):
                wd.fresh_core_profile()
            self.assertFalse(wd.s_fresh_eligible())
        # Every reader agrees on the S identity: Python reader and schema enum.
        schema = json.loads((ROOT / ".agents/orchestration/runtime-state.common.schema.json").read_text(encoding="utf-8"))
        text = json.dumps(schema)
        self.assertIn(self.S_PROFILE, text)
        self.assertEqual(wd.core_contract_profile({"contract_profile": self.S_PROFILE}), wd.S_CONTRACT_PROFILE)
        # A held creation request on an enabled switch is refused with unchanged bytes for the held lane.
        ref, digest = self.s_state("wf-held")
        original = (self.root / ref).read_bytes()
        with self.assertRaises(CheckError):
            publish(self.root, ref, digest)
        self.assertEqual((self.root / ref).read_bytes(), original)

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

    def test_shared_checkout_primary_and_linked_bootstrap_preserve_other_workflow(self):
        linked = self.linked_worktree("linked-shared")
        for where in (self.root, linked):
            for enrolled in (False, True):
                with self.subTest(checkout=where.name, harness=enrolled):
                    suffix = "h" if enrolled else "d"
                    first_id, second_id = "first-" + suffix, "second-" + suffix
                    try:
                        self.bootstrap_in(where, first_id, enrolled=enrolled)
                    except CheckError as exc:
                        self.fail("shared primary/linked bootstrap was refused: " + str(exc))
                    first = where / f".agents/orchestration/runtime/{first_id}.json"
                    before = first.read_bytes()
                    dirty = where / "unfinished.txt"
                    dirty.write_bytes(b"unfinished operator edit\n")
                    try:
                        result = self.bootstrap_in(where, second_id, enrolled=enrolled)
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
            result = self.bootstrap_in(self.root, "successor", enrolled=False)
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
        first = self.bootstrap_in(linked, "w1", enrolled=False)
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
        with patch("workflow_definition.S_PROFILE_WRITER_ENABLED", True):
            with self.assertRaisesRegex((CheckError, ValueError), "(?i)configuration"):
                self.bootstrap_in(linked, "w1")

    @unittest.skipUnless(default_live_enabled(), "Active v6 bootstrap profile parity")
    def test_checked_bootstrap_replay_uses_pinned_not_fresh_profile(self):
        from unittest.mock import patch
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
                     patch("workflow_definition.S_PROFILE_WRITER_ENABLED", True):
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
