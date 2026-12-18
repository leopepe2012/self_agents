"""Real Git/CLI candidate planning and intent publication, not installed OMP."""
import errno
import json
import os
import stat
import re
from base64 import b64encode as _b64
import contextlib
import copy
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
from pathlib import Path

from test_check_knowledge_targets import Workspace, REPO_ROOT, WORKFLOW_ID, sha256
sys.path.insert(0, str(REPO_ROOT / ".agents/scripts"))
from check_knowledge_targets import (capture_v2_baseline, make_scope_check, status_preview,
    direct_plan_content_only, canonical_digest, RECONCILE_CONTRACT, SCOPE_CHECK)
from knowledge_bootstrap import canonical_bytes, fragment
from knowledge_activation import plan_check, bind_checked, publish_update
from knowledge_core import (context, prepare, resolve, CLAIM, complete, completed_blocked_review,
    logical_slot, MUTATION, RESOLUTION, closed)
from knowledge_transition import model, publish as publish_transition
from check_result_contract import build_report
from test_check_result_contract import build_dispatch, build_result, build_evidence, DATA_REL, GATE
from knowledge_recovery import (historical, recovery_status, interrupted, retained_parent,
    retained_writer, no_start, partial_mutation, admission_refusal, historical_stage)
from knowledge_lifecycle import lifecycle_ref, current_binding, for_resolution
from knowledge_recovery_control import retained_lock, orphan_arm, retained_binding, recover_binding
from runtime_state_publication import state_lock
from check_knowledge_targets import CheckError
import argparse


def remove_git_dir(path):
    """Remove a fixture .git directory; Git object files are read-only on Windows."""
    def writable(func, target, _error):
        os.chmod(target, stat.S_IWRITE)
        func(target)
    shutil.rmtree(path, onexc=writable)


@contextlib.contextmanager
def s_writer_enabled():
    """Fixture-only S writer switch: in-process patch plus a sitecustomize for child CLIs.

    Children cannot inherit a Python patch of the release switch, so a temporary
    `sitecustomize` (outside the repository) flips the same module constant in each child
    interpreter. No production file or flag is edited; both are undone on exit.
    """
    with tempfile.TemporaryDirectory() as shim:
        Path(shim, "sitecustomize.py").write_text(
            "import sys\nsys.path.insert(0, %r)\nimport workflow_definition\n"
            "workflow_definition.S_PROFILE_WRITER_ENABLED = True\n" % str(REPO_ROOT / ".agents/scripts"),
            encoding="utf-8")
        previous = os.environ.get("PYTHONPATH")
        os.environ["PYTHONPATH"] = shim + (os.pathsep + previous if previous else "")
        try:
            with patch("workflow_definition.S_PROFILE_WRITER_ENABLED", True):
                yield
        finally:
            if previous is None:
                os.environ.pop("PYTHONPATH", None)
            else:
                os.environ["PYTHONPATH"] = previous


class SNativeStop(Exception):
    """Fixture builder reached the armed, unclaimed correction it was asked to capture."""


S_GUARD_JS = r"""
import { pathToFileURL } from 'node:url';
const cfg = JSON.parse(process.env.S_GUARD_CFG);
const { createCoreTaskGuard } = await import(pathToFileURL(cfg.repo + '/.agents/scripts/knowledge-core-task-guard.mjs').href);
const warnings = [];
console.warn = (...args) => warnings.push(args.join(' '));
import { spawnSync } from 'node:child_process';
// The same activation-publish CLI the guard defaults to; only the failure text keeps stderr for diagnosis.
const runner = (root, workflow, expected, request, operation = 'claim') => {
  const result = spawnSync('python', [cfg.repo + '/.agents/scripts/knowledge_runtime.py', '--root', '.', '--state',
    '.agents/orchestration/runtime/' + workflow + '.json', '--phase', 'activation-publish', '--publish-operation', operation,
    '--expected-state-sha256', expected, '--core-request', request.ref], { cwd: root, encoding: 'utf8', timeout: 120000 });
  if (result.error || result.status !== 0) throw new Error('claim refused: ' + (result.stdout || '') + (result.stderr || '') + (result.error?.message || ''));
};
const guard = createCoreTaskGuard(runner);
const ctx = { cwd: cfg.root, agent: { kind: 'main' }, sessionManager: { getSessionFile: () => cfg.main } };
const done = (ok, message) => { process.stdout.write(JSON.stringify({ ok, message, warnings })); process.exit(0); };
try {
  const marker = cfg.correction
    ? 'KNOWLEDGE_CORE_CORRECTION ' + cfg.parentDispatch + ' ' + cfg.index + ' ' + cfg.boundary.sha256
    : 'KNOWLEDGE_CORE_BOUNDARY ' + cfg.dispatch + ' ' + cfg.boundary.sha256;
  const event = { toolName: 'task', toolCallId: cfg.call, input: { tasks: [{ agent: cfg.role, task: 'Assignment\n' + marker }] } };
  if (cfg.phases.includes('before')) {
    const verdict = guard.before(event, ctx);
    if (verdict) done(false, verdict.reason);
  } else {
    guard.attach(ctx);
  }
  if (cfg.phases.includes('lifecycle')) {
    const native = { parentToolCallId: cfg.call, index: 0, agent: cfg.role, id: cfg.child, sessionFile: cfg.session };
    guard.lifecycle({ ...native, status: 'started' });
    guard.lifecycle({ ...native, status: cfg.status });
  }
  done(warnings.length === 0, warnings.join('; '));
} catch (error) { done(false, String(error.message)); }
"""


def s_guard_run(root, main_session, **cfg):
    """Drive the real native guard (committed callbacks, real claim CLI) from a fixture process."""
    cfg.update(repo=str(REPO_ROOT), root=str(root), main=str(main_session))
    run = subprocess.run(["node", "--input-type=module", "-"], input=S_GUARD_JS, cwd=root, capture_output=True,
                         text=True, encoding="utf-8", timeout=300,
                         env={**os.environ, "S_GUARD_CFG": json.dumps(cfg)})
    outcome = json.loads(run.stdout.strip().splitlines()[-1]) if run.stdout.strip() else {"ok": False, "message": run.stderr}
    assert run.returncode == 0 and outcome["ok"], (outcome, run.stderr)
    return outcome


def read_chain_and_verify(fx):
    """In-process reopen with the production readers (a second reader beside the fresh process)."""
    from knowledge_transition_history import verify_correction_chain
    state = fx.state()
    return verify_correction_chain(fx.root, state, historical=False)


def s_format_defect(fx):
    """Leave the real PRE report with a format-only defect (flow row for the canonical block row).

    The facts are unchanged, but `validate_tester_delivery` refuses it, so a charged correction can fix it.
    """
    from knowledge_stage_evidence import validate_tester_delivery
    path = fx.root / (fx.folder + "pre-test-report.md")
    original = path.read_bytes()
    defect = re.sub(r"(?m)^(\s+)- artifact_id: (\S+)\n\s+requirement_or_case_ids: (\[[^\n]*\])\n\s+observation: (\S+)",
                    r"\1- {artifact_id: \2, requirement_or_case_ids: \3, observation: \4}",
                    original.decode("utf-8")).encode()
    fx.test.assertNotEqual(defect, original)
    path.write_bytes(defect)
    with fx.test.assertRaises(CheckError):
        validate_tester_delivery(fx.root, fx.state(), defect)
    return original, defect


class SLifecycle:
    """Private copy of one real isolated-S lifecycle capture (flex-v2 state driven through `run_stages`).

    Only the fixture S writer switch is patched. Publication goes through `publish_update`
    (state CAS), readers are the production closed/chain/historical readers and nothing is
    stubbed; evidence helpers here only build immutable request bytes and fixture native records.
    """

    def __init__(self, test, capture=None, limits=None, corrected=False, *, root=None, rooted=False):
        from knowledge_provenance import store as provenance_store
        self.test = test
        self.workflow = WORKFLOW_ID
        self.state_ref = f".agents/orchestration/runtime/{self.workflow}.json"
        self.folder = f".agents/orchestration/runtime/{self.workflow}-evidence/"
        if root is not None:
            # Attached to the live lifecycle drive itself (the writer switch is already enabled there).
            self.root = root
        else:
            captures = core_lifecycle_captures(s_limits=limits or {}, s_correct=corrected, s_root=rooted)
            self.root = Path(tempfile.mkdtemp(prefix="s-lifecycle-"))
            test.addCleanup(remove_git_dir, self.root)
            shutil.copytree(captures[capture], self.root, dirs_exist_ok=True)
            binding = self.root / ".agents/orchestration/runtime/.knowledge-core-session-binding.json"
            data = json.loads(binding.read_text(encoding="utf-8"))
            data["workspace"] = str(self.root.resolve())
            binding.write_text(json.dumps(data), encoding="utf-8")
            writer = patch("workflow_definition.S_PROFILE_WRITER_ENABLED", True)
            writer.start()
            test.addCleanup(writer.stop)
        binding = json.loads((self.root / ".agents/orchestration/runtime/.knowledge-core-session-binding.json").read_text("utf-8"))
        self.owner = binding["session_sha256"]
        self.store = lambda kind, value: provenance_store(self.root, self.workflow, kind, value)

    def classify_independent(self, request_id, subject, *, rule="format.defect", kind="artifact"):
        """One independent root with five real proofs, published through the state CAS."""
        proofs = {name: self.save(f"{subject}-{name}.json", {"subject": subject, "name": name})
                  for name in ("support", "delta", "rule_region", "before_check", "after_check")}
        data = {"rule_code": rule, "subject_kind": kind, "subject_id": subject,
                "diagnosis": "failure of " + subject, "relation": "independent", "parent_root_ids": [],
                **{name: proofs[name] for name in ("delta", "rule_region", "before_check", "after_check")}}
        ref, _ = self.decision(request_id, "classification", data, [proofs["support"]])
        return ref

    def state(self):
        return json.loads((self.root / self.state_ref).read_text(encoding="utf-8"))

    def knowledge(self):
        return self.state()["execution"]["project_knowledge"]

    def state_bytes(self):
        return (self.root / self.state_ref).read_bytes()

    def save(self, name, value=None, *, raw=None):
        from knowledge_correction_lineage import canonical_bytes as lineage_bytes
        data = raw if raw is not None else lineage_bytes(value)
        path = self.root / (self.folder + name)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        return {"ref": self.folder + name, "sha256": sha256(data)}

    def publish(self, operation, request):
        return publish_update(self.root, self.state_ref, sha256(self.state_bytes()), operation, request)

    def refused(self, operation, request, code=None, text=None):
        """Publication must refuse with the intended invariant and leave authoritative state untouched."""
        before = self.state_bytes()
        with self.test.assertRaises(CheckError) as caught:
            self.publish(operation, request)
        if code is not None:
            self.test.assertEqual(caught.exception.code, code, str(caught.exception))
        if text is not None:
            self.test.assertRegex(str(caught.exception), text)
        self.test.assertEqual(self.state_bytes(), before)
        return caught.exception

    def frame(self, request_id, operation="record-correction-decision"):
        """Frontier frame built by the production frontier readers (not hand-assigned counters)."""
        from knowledge_activation import _s_frontier, _s_frame
        from knowledge_correction_lineage import project
        state = self.state()
        k, workflow, policy, records, events, resolve, pending, children = _s_frontier(self.root, state, operation)
        view = project(policy, records, events, resolve, pending=pending, children=children)
        return _s_frame(state, k, policy, records, view, request_id, pending=pending)

    def frame_held(self, request_id):
        """The frame the same decision would state were the frontier not held (used for refusal controls)."""
        from knowledge_core import pointer
        from knowledge_activation import _s_frame
        from knowledge_correction_lineage import project, read_chain, read_children
        from knowledge_retry_policy import pinned_policy
        state = self.state()
        k = state["execution"]["project_knowledge"]
        policy = pinned_policy(self.root, k, self.workflow, workflow_name=state["workflow_name"])
        records = closed(self.root, self.workflow, k)
        events, resolve = read_chain(self.root, self.workflow, k)
        active = k.get("outstanding_boundary") or k.get("expected_review")
        pending = pointer(self.root, self.workflow, active) if active else None
        view = project(policy, records, events, resolve, pending=pending, children=read_children(self.root, self.workflow, k))
        return _s_frame(state, k, policy, records, view, request_id, pending=pending)

    def decision(self, request_id, kind, data, evidence, approval=None):
        from knowledge_correction_lineage import DECISION_CONTRACT
        try:
            frame = self.frame(request_id)
        except CheckError as error:
            if error.code != "correction_held":
                raise
            frame = self.frame_held(request_id)
        payload = {"contract": DECISION_CONTRACT, **frame, "kind": kind, "approval": approval,
                   "evidence": evidence, "data": data}
        return self.save("decision-" + request_id + ".json", payload), payload

    def pointer_of(self, ref):
        return {"ref": ref, "sha256": sha256((self.root / ref).read_bytes())}

    def parent_observation(self, parent):
        """The retained native-context observation of the claimed parent (written by the lifecycle drive)."""
        return self.pointer_of(self.folder + parent["dispatch_id"] + "-context.json")

    def native_child(self, active, boundary, claim, artifact, *, status="completed"):
        """Fixture native child records for one charged correction boundary; the real capture parser runs on them.

        `status="started"` stops before any terminal (live or uncertain child); `finish_native` completes it.
        """
        from harness_evidence_fixture import NativeEvidenceFixture, MODEL
        from capture_context_observation import selected_gate
        did = boundary["dispatch_id"]
        session = Path(tempfile.mkdtemp(prefix="s-child-")) / (did + ".jsonl")
        self.test.addCleanup(shutil.rmtree, session.parent, ignore_errors=True)
        transcript = NativeEvidenceFixture.transcript(action="write", action_path=artifact)
        session.write_bytes(transcript.replace(b".codex/AGENTS.md", selected_gate(self.root, MODEL).encode()))
        session_sha = sha256(str(session.resolve()).encode())
        name = lambda phase: lifecycle_ref(self.workflow, active, phase).split(self.folder)[-1]
        admission = self.save(name("admitted"), {
            "contract": "knowledge-core-native-admission/v1", "workflow_id": self.workflow, "boundary": active,
            "claim": claim, "dispatch_id": did, "role": boundary["role"], "state": boundary["state"],
            "owner": self.owner, "tool_call_id": did, "index": 0})
        started = self.save(name("started"), {
            "contract": "knowledge-core-native-start/v1", "admission": admission, "child_id": did,
            "session_sha256": session_sha})
        self.sessions = getattr(self, "sessions", {})
        self.sessions[did] = (session, admission, started, session_sha, name("terminal"))
        return None if status == "started" else self.finish_native(boundary, active, status)

    def finish_native(self, boundary, active, status="completed"):
        from capture_context_observation import capture as capture_observation
        did = boundary["dispatch_id"]
        session, admission, started, session_sha, terminal = self.sessions[did]
        self.save(terminal, {"contract": "knowledge-core-native-terminal/v1", "admission": admission,
                             "started": started, "child_id": did, "session_sha256": session_sha, "status": status})
        if status != "completed":
            return None
        observed = capture_observation(self.root, self.workflow, active, session)
        self.test.assertEqual(observed["verdict"], "evidenced", observed)
        return self.save(did + "-context.json", observed)

    def finish_child(self, result, *, status="completed", expect=None, successor=None):
        """Terminal native record, then the real resolve and commit of an opened child."""
        import knowledge_return_correction as correction
        result.observation = self.finish_native(result.boundary, result.ref, status)
        request = {"context_observation": result.observation} if result.observation else {}
        if successor is not None:
            request["successor"] = successor
        value = correction.resolve(self.root, self.state(), request)["resolution"]
        if expect is not None:
            self.test.assertEqual(value["outcome"], expect, value)
        result.resolution = value
        result.resolution_ref = self.save(f"{result.parent['dispatch_id']}-c{result.index}-resolution.json", value)
        request["resolution"] = result.resolution_ref
        self.test.assertEqual(self.publish("correction-commit", request)["outcome"], "correction_committed")
        return result

    def child(self, *, roots=(), edit=None, status="completed", mode="default", supersedes=None, successor=None,
              request_id=None, settle=True, expect=None, index_ptr=None, veto=False, ret=None, ordinary=None):
        """Real prepare -> arm -> claim -> native child -> resolve -> commit of one charged S correction.

        `edit` is the bytes the child leaves in the canonical artifact (None keeps it unchanged).
        `ret`/`ordinary` select the implementer-return kind: the ORIGINAL return pointer and its ordinary evidence.
        Returns a namespace of the retained boundary, claim, observation and (when settled) resolution.
        """
        import knowledge_return_correction as correction
        from types import SimpleNamespace
        from knowledge_artifact_history import retain_bytes
        state = self.state()
        k = state["execution"]["project_knowledge"]
        active = k.get("outstanding_boundary") or k.get("expected_review")
        parent = correction.pointer(self.root, self.workflow, active)
        claim = k["dispatch_claim"]
        did = parent["dispatch_id"]
        lineage = k.get("correction_lineage", {}).get(did, [])
        index = len(lineage) + 1
        kind, allowed = correction.canonical_artifacts(state, parent, {"raw_return": ret} if ret else {})
        if lineage:
            originals = correction.pointer(self.root, self.workflow, lineage[0]["boundary"])["originals"]
        else:
            originals = [{"original": {"ref": ref, "sha256": sha256((self.root / ref).read_bytes())},
                          "snapshot": retain_bytes(self.root, self.workflow, (self.root / ref).read_bytes())}
                         for ref in allowed]
        request_value = {"contract": correction.S_REQUEST, "workflow_id": self.workflow,
                         "request_id": request_id or f"{did}-c{index}-request", "prior_head": k.get("correction_head"),
                         "parent_boundary": active, "parent_claim": claim, "intent_digest": parent["intent_digest"],
                         "root_ids": sorted(roots), "mode": mode, "originals": originals}
        dispatch = self.save(f"{did}-c{index}-dispatch.json", {
            "dispatch_id": f"{did}-c{index}", "workflow_id": self.workflow, "agent": parent["role"],
            "current_state": parent["state"], "receipt_policy": "model-gate/v1",
            "agent_config": {"model": "openai-codex/gpt-6-astra"}})
        request = {"dispatch": dispatch, "context_observation": self.parent_observation(parent),
                   "correction": self.save(f"{did}-c{index}-request.json", request_value)}
        if ret is not None:
            request.update(raw_return=ret, ordinary_evidence=ordinary)
        if supersedes is not None:
            request["supersedes"] = supersedes
        if index_ptr is not None:
            request["index"] = index_ptr
        boundary = correction.prepare(self.root, state, request)["boundary"]
        ref = self.save(f"{did}-c{index}-boundary.json", boundary)
        self.test.assertEqual(self.publish("correction-arm", {"boundary": ref})["outcome"], "correction_armed")
        claim_ptr = self.save(f"{did}-c{index}-claim.json", {
            "contract": CLAIM, "workflow_id": self.workflow, "boundary": ref, "dispatch_id": boundary["dispatch_id"],
            "intent_digest": boundary["intent_digest"]})
        self.test.assertEqual(self.publish("correction-claim", {"boundary": ref, "claim": claim_ptr})["outcome"], "claimed")
        result = SimpleNamespace(boundary=boundary, ref=ref, claim=claim_ptr, parent=parent, active=active,
                                 parent_claim=claim, observation=None, resolution=None, resolution_ref=None, index=index)
        if edit is not None:
            (self.root / allowed[0]).write_bytes(edit)
        if veto:
            # Exact claimed veto: the owner refused before any native admission (no child session exists).
            self.save(lifecycle_ref(self.workflow, ref, "vetoed").split(self.folder)[-1], {
                "contract": "knowledge-core-native-veto/v1", "workflow_id": self.workflow, "boundary": ref,
                "claim": claim_ptr, "dispatch_id": boundary["dispatch_id"], "role": boundary["role"],
                "state": boundary["state"], "owner": self.owner, "tool_call_id": boundary["dispatch_id"], "index": 0,
                "reason": "fixture owner veto before native start"})
            value = correction.resolve(self.root, self.state(), {})["resolution"]
            if expect is not None:
                self.test.assertEqual(value["outcome"], expect, value)
            result.resolution = value
            result.resolution_ref = self.save(f"{did}-c{index}-resolution.json", value)
            self.test.assertEqual(self.publish("correction-commit", {"resolution": result.resolution_ref})["outcome"],
                                  "correction_committed")
            return result
        self.native_child(ref, boundary, claim_ptr, allowed[0], status="started")
        if status == "started":
            return result
        if not settle:
            result.observation = self.finish_native(boundary, ref, status)
            return result
        return self.finish_child(result, status=status, expect=expect, successor=successor)

    def projection(self):
        """Production verified view (closed records, children, decision chain) of the reopened state."""
        from knowledge_retry_policy import pinned_policy
        from knowledge_correction_lineage import verify_state, pending_boundary
        state = self.state()
        k = state["execution"]["project_knowledge"]
        policy = pinned_policy(self.root, k, self.workflow, workflow_name=state["workflow_name"])
        records = closed(self.root, self.workflow, k)
        pending = pending_boundary(self.root, self.workflow, k)
        return policy, verify_state(self.root, self.workflow, k, policy, records, pending=pending)

    def grant(self, request_id, rows, *, user_text="Yes, grant exactly these increases.", reason="approved increase",
              confirmed=True, stop_reasons=None):
        """Exact S grant receipt whose confirmation binds the whole displayed vector (verbatim approval)."""
        from knowledge_retry_extension import CONTRACT_V2, CONFIRMATION_V2
        _, view = self.projection()
        receipt = {"contract": CONTRACT_V2, "previous_extension": view["last_extension"], "reason": reason,
                   "window_id": view["window_id"], "checkpoint_root_ids": view["pending_checkpoint_root_ids"],
                   "changes": rows, **self.frame(request_id, "extend-retry-budget")}
        if stop_reasons is not None:
            receipt["stop_reasons"] = stop_reasons  # e.g. the incomplete frame a root-only display would show
        confirmation = self.save("grant-confirmation-" + request_id + ".json", {
            "contract": CONFIRMATION_V2, "confirmed": confirmed, "user_text": user_text,
            "extension": copy.deepcopy(receipt)})
        receipt["confirmation"] = confirmation
        return self.save("grant-" + request_id + ".json", receipt), receipt

    def defer_decision(self, request_id, boundary, obligation, *, owner="tester", impact="one nonblocking verification shortfall",
                       revisit="next release", gate="TESTING", cycle=0, category="unmet_test", user_text=None):
        """One per-item `defer` decision: independent proof, verbatim approval bound to the receipt, state CAS."""
        from knowledge_correction_lineage import DECISION_CONTRACT
        from advisor_reconciliation_runtime import APPROVAL_CONTRACT
        # Independent proof: a fresh execution of the same fixture check, with its exit code and output retained.
        check = subprocess.run([sys.executable, "-c", "assert 1 == 2, 'fixture check " + obligation + " fails'"],
                               capture_output=True, text=True)
        proof = self.save(f"defer-proof-{obligation}.json", {"independent_rerun": True, "obligation": obligation,
                          "exit": check.returncode, "output": check.stdout + check.stderr})
        item = {"gate": gate, "cycle": cycle, "boundary": boundary, "obligation_id": obligation, "category": category,
                "impact": impact, "owner": owner, "revisit_condition": revisit, "proof": proof}
        payload = {"contract": DECISION_CONTRACT, **self.frame(request_id), "kind": "defer", "approval": None,
                   "evidence": [proof], "data": {"items": [item]}}
        approval = self.save(f"defer-approval-{obligation}.json", {
            "contract": APPROVAL_CONTRACT, "workflow_id": self.workflow, "request_id": request_id, "confirmed": True,
            "user_text": user_text or f"Yes, defer {obligation} exactly.",
            "subject_digest": canonical_digest({k: v for k, v in payload.items() if k != "approval"})})
        payload["approval"] = approval
        ref = self.save("decision-" + request_id + ".json", payload)
        self.publish("record-correction-decision", {"decision": ref})
        return item, approval

    def sealed_successor(self):
        """Real sealed-tester correction: an equivalent reformat, a corrected sealed child and its published successor."""
        from types import SimpleNamespace
        from knowledge_core import pointer
        from knowledge_result_lineage import matches
        state = self.state()
        k = state["execution"]["project_knowledge"]
        block = state["execution"]["dispatch_return"]
        seal, report_ref = block["delivery_revision"], block["delivered_report"]["ref"]
        active = k["outstanding_boundary"]
        parent = pointer(self.root, self.workflow, active)
        live = self.root / report_ref
        original = live.read_bytes()
        rows = matches(state, parent["dispatch_id"])
        index_pin = rows[0]["candidate"] if rows else None
        corrected = original + b"  "
        successor = {"ref": report_ref, "sha256": sha256(corrected)}
        live.write_bytes(original + b" ")                        # the equivalent reformat to be corrected
        child = self.child(mode="sealed", supersedes=seal, index_ptr=index_pin, edit=corrected, successor=successor,
                           expect="corrected")
        self.test.assertEqual(self.publish("redeliver", {"report": successor, "supersedes": seal,
                                                         "correction_reason": "equivalent reformat"})["outcome"],
                              "delivery_revised")
        return SimpleNamespace(active=active, parent=parent, seal=seal, report_ref=report_ref, original=original,
                               corrected=corrected, successor=successor, child=child,
                               revision=self.state()["execution"]["dispatch_return"]["delivery_revision"])

    def fresh_verify(self, historical=False):
        """Independent process reopens the retained state with the production readers."""
        script = (
            "import json,sys\nfrom pathlib import Path\nsys.path.insert(0, sys.argv[1])\n"
            "from check_knowledge_targets import CheckError\nfrom knowledge_core import closed\n"
            "from knowledge_transition_history import verify_correction_chain\n"
            "root, ref, historical = Path(sys.argv[2]), sys.argv[3], sys.argv[4] == '1'\n"
            "state = json.loads((root / ref).read_text(encoding='utf-8'))\n"
            "try:\n    closed(root, state['workflow_id'], state['execution']['project_knowledge'], historical=historical)\n"
            "    verify_correction_chain(root, state, historical=historical)\n    print(json.dumps({'ok': True}))\n"
            "except CheckError as error:\n    print(json.dumps({'ok': False, 'code': error.code, 'message': str(error)}))\n")
        with s_writer_enabled():
            run = subprocess.run([sys.executable, "-c", script, str(REPO_ROOT / ".agents/scripts"), str(self.root),
                                  self.state_ref, "1" if historical else "0"],
                                 capture_output=True, text=True, encoding="utf-8", timeout=120)
        self.test.assertEqual(run.returncode, 0, run.stdout + run.stderr)
        return json.loads(run.stdout.strip().splitlines()[-1])


class CandidateIntegrationTests(unittest.TestCase):
    def test_direct_revision_control_exception_is_content_only(self):
        plan=".agents/plans/fixture/implementation.md"
        base={"contract":SCOPE_CHECK,"planned_paths":["src/a.py"],"plan_ref":plan,"plan_digest":"a"*64,"policy_digest":"b"*64,
              "staging_ref":None,"staging_digest":None,"staging_schedule":None,
              "controls":{plan:{"kind":"tracked_plan","entry":{"sha256":"a"*64,"mode":0o644},
                                "index_entry":"100644 "+"c"*40+" 0"}}}
        revised=copy.deepcopy(base)
        revised["plan_digest"]=revised["controls"][plan]["entry"]["sha256"]="d"*64
        self.assertTrue(direct_plan_content_only(base,revised))
        for key,value in (("planned_paths",["src/a.py","src/b.py"]),("staging_ref","new-schedule"),
                          ("staging_digest","e"*64),("staging_schedule",{"writer":"different"}),
                          ("plan_ref","other.md"),("policy_digest","f"*64)):
            with self.subTest(key=key):
                bad=copy.deepcopy(revised);bad[key]=value
                self.assertFalse(direct_plan_content_only(base,bad))
        for key,value in (("kind","ignored_runtime"),):
            bad=copy.deepcopy(revised);bad["controls"][plan][key]=value
            self.assertFalse(direct_plan_content_only(base,bad))
        # Index membership is not content identity (DEC-001): a record that
        # differs only in index_entry is not a content-only refusal by itself.
        bad=copy.deepcopy(revised);bad["controls"][plan]["index_entry"]="100644 "+"e"*40+" 0"
        self.assertTrue(direct_plan_content_only(base,bad))
        bad=copy.deepcopy(revised);bad["controls"][plan]["entry"]["mode"]=0o755
        self.assertFalse(direct_plan_content_only(base,bad))
        bad=copy.deepcopy(revised);bad["controls"]["another.md"]=copy.deepcopy(bad["controls"][plan])
        self.assertFalse(direct_plan_content_only(base,bad))

    def test_disabled_checked_intent_all_delivery_names(self):
        self.exercise_disabled_intent()

    def test_vp015_unprofiled_index_refusal_preserves_state(self):
        diagnostic, before, after = self.run_stages(lifecycle=True, active_v6=True, index_refusal=True)
        self.assertEqual(after, before)
        self.assertIn("Protected indexing requires pinned B2 profile", diagnostic)

    def test_interrupted_native_execution_recovery_and_retry(self):
        self.exercise_disabled_intent(recovery=True)

    def test_claimed_native_veto_recovery_and_retry(self):
        self.exercise_disabled_intent(recovery=True,veto=True)

    def test_v20_initial_registry_conflict_survives_activation_adapter(self):
        self.exercise_disabled_intent(registry_conflict=True)

    def test_w04_sequential_explicit_units(self):
        self.exercise_disabled_intent(multi_unit=True)

    def test_w04b_pre_unit_mapping_revision_requires_reapproval(self):
        self.run_stages(lifecycle=True,active_v6=True,revision=True,unit_revision=True)

    def test_w06_logical_pre_debt_migration_reapproval(self):
        self.run_stages(lifecycle=True,active_v6=True,revision=True,unit_revision=True,
                        capture="greenfield",logical_staging=True,capture_pre_revision=True)

    def test_w06_repeated_logical_pre_debt_migration(self):
        self.run_stages(lifecycle=True,active_v6=True,revision=True,unit_revision=True,
                        capture="greenfield",logical_staging=True,capture_pre_revision=2)

    def test_w06_migrated_capture_then_settled_remediation(self):
        self.run_stages(lifecycle=True,active_v6=True,revision=True,unit_revision=True,
                        capture="greenfield",logical_staging="skip_frontier",capture_pre_revision=2,
                        remediation="production",expand_scope=True,capture_post_revision=True)

    def test_w06_post_unit_remediation_reapproval_retains_aggregate(self):
        self.run_stages(lifecycle=True,active_v6=True,remediation="production",
                        expand_scope=True,remediation_units=True)

    def test_w06_enabled_no_capture_post_unit_remediation(self):
        self.run_stages(lifecycle=True,active_v6=True,remediation="production",
                        expand_scope=True,remediation_units=True,capture="no-capture")

    def test_w06_settled_capture_post_unit_remediation(self):
        for mode in (True,"skip_frontier"):
            with self.subTest(logical_staging=mode):
                self.run_stages(lifecycle=True,active_v6=True,remediation="production",
                    expand_scope=True,capture="greenfield",logical_staging=mode,capture_post_revision=True)

    def test_w06_traced_post_unit_remediation_preserves_completed_ownership(self):
        self.run_stages(lifecycle=True,active_v6=True,remediation="production",
                        expand_scope=True,remediation_units=True,planning_trace=True)

    def test_w06_independent_unit_prepare_and_arm_exclusion(self):
        self.exercise_disabled_intent(multi_unit=True,independent_units=True)

    def test_w04c_ordered_handover_failed_successor_retry(self):
        self.exercise_disabled_intent(multi_unit=True,shared_handover=True)

    def test_w04b_post_repair_dependency_revalidation_lifecycle(self):
        for mode in ("mutate", "revalidate"):
            with self.subTest(mode=mode):
                self.exercise_disabled_intent(multi_unit=True, post_repair=mode)

    def test_w06_shared_post_repair_dependency_revalidation(self):
        self.exercise_disabled_intent(multi_unit=True,shared_handover=True,post_repair="revalidate")

    # --- Slice 3b GAP-1: isolated end-to-end S unit lifecycles through the real Git/CLI publishers ---
    # Only the fixture S switch is enabled (in-process and via a sitecustomize shim for child CLIs, nothing in the
    # repository is edited); every state, claim, lock, native-lifecycle record and replay below is the production code.
    def test_s3b_gap1_sequential_units_settle_reopen_and_exclude_a_second_claim(self):
        """VP-002 / VP-005 / VP-007: sequential slots settle and replay; a held claim excludes another unit; crash points stay inert."""
        self.exercise_disabled_intent(multi_unit=True, s_profile=True)

    def test_s3b_gap1_ordered_handover_failed_successor_retry_and_editor_history(self):
        """VP-002 / VP-005 / VP-006: A -> B handover, failed reconciled B edit and its retry keep every edit; A is a stale owner afterwards."""
        self.exercise_disabled_intent(multi_unit=True, shared_handover=True, post_repair="revalidate", s_profile=True)

    def test_s3b_gap1_independent_units_race_for_one_boundary(self):
        """VP-005: two prepared units race for one checkout; exactly one arms and the other is refused on every surface."""
        self.exercise_disabled_intent(multi_unit=True, independent_units=True, s_profile=True)

    def test_s3b_gap1_logical_writer_failed_post_repair_and_same_entry_tester_retry(self):
        """VP-003 / VP-004 / VP-007: accepted logical writer, real failed tester, qualified same-slot retry, repair entry, review, replay."""
        self.exercise_disabled_intent(multi_unit=True, post_repair="revalidate", staged_repair=True, s_profile=True,
                                      s_tester_retry=True)

    def test_s3b_gap_vp002_unit_correction_child_publication_grant_and_second_stop(self):
        """VP-002 / REQ-002,003,010: a real correction child on unit B's own slot, through the real Git/CLI lifecycle.

        Root R is recorded before A. After accepted A, B's malformed return is corrected by real charged children under a
        workflow total of 1: see `s3b_unit_child_scenario` for the publication, replay, stop, grant and second-stop checks.
        """
        self.exercise_disabled_intent(multi_unit=True, s_profile=True, s_unit_child="with_git")

    def test_s3b_vp002_retained_history_with_children_and_grants_replays_without_git(self):
        """VP-002 / AC-009: the same lifecycle's terminal retained history (settled children, both grants) replays after
        the Git checkout is removed, as every other retained-history flow does."""
        self.exercise_disabled_intent(multi_unit=True, s_profile=True, s_unit_child="without_git")

    def post_writer_assessment_of(self, error, unit, doc):
        """Parse the S stop-and-ask refusal and assert its DEC-001 fields for `unit` and the pending target `doc`."""
        self.assertEqual(error.code, "post_writer_knowledge_debt")
        text = str(error)
        self.assertIn("Stop and ask", text)
        self.assertNotIn("BLOCKED", text)
        return self.assert_post_writer_assessment(json.loads(text.split(" Assessment: ", 1)[1]), unit, doc)

    def retained_post_writer_reference(self, root, state):
        """CR-012: the expected assessment evidence EXCEPT the observation, from retained fixture records only.

        The writer dispatch ID/ref and result receipt come from the accepted TASK-002 history record, the outstanding
        boundary and preflight pointers from the fixture's own saved files; none is read from a production assessment.
        """
        k, workflow = state["execution"]["project_knowledge"], state["workflow_id"]
        folder = f".agents/orchestration/runtime/{workflow}-evidence/"

        def retained(pointer):
            data = (root/pointer["ref"]).read_bytes()
            self.assertEqual(sha256(data), pointer["sha256"])
            return json.loads(data)

        def saved_pointer(name):
            return {"ref": folder+name, "sha256": sha256((root/(folder+name)).read_bytes())}
        boundary = retained(k["outstanding_boundary"])
        self.assertEqual(boundary["dispatch_id"], "unit-first-repair")
        self.assertEqual(k["outstanding_boundary"], saved_pointer("unit-first-repair-boundary.json"))
        preflight = saved_pointer("unit-first-repair-preflight.json")
        self.assertEqual(boundary["preflight"], preflight)
        self.assertEqual(retained(preflight).get("pending") or [], [])
        accepted = []
        for ref in k["boundary_history"]:
            resolution = retained(ref)
            written = retained(resolution["boundary"])
            if (resolution["outcome"] == "accepted" and written.get("execution_unit_id") == "TASK-002"
                    and written["intent_digest"] == boundary["intent_digest"]):
                accepted.append((written, resolution))
        self.assertEqual(len(accepted), 1)
        written, resolution = accepted[0]
        self.assertEqual(written["dispatch_id"], "unit-second")
        self.assertEqual(written["dispatch"], saved_pointer("unit-second-dispatch.json"))
        self.assertEqual(retained(resolution["receipt"])["dispatch_id"], "unit-second")
        return {"writer": {"dispatch": "unit-second", "dispatch_ref": written["dispatch"],
                           "result_receipt": resolution["receipt"]},
                "boundary": k["outstanding_boundary"], "preflight": preflight, "preflight_status": "clean"}

    def s3b_armed_recovery(self, root, state_ref, uid, *, doc=None):
        """CR-011 / CR-003 on the real armed (outstanding, unclaimed) earlier-unit boundary, read-only.

        Clean facts show neither recovery key nor an observation issue (an unstaged unit is the control: `doc` None).
        With `doc` (the staged POST repair) a reopened target keeps rollback and pending rows on both recovery keys with
        the original observation issue. Authority and evidence errors raised inside the real `reconcile_intent` keep their
        code, carry no observation and never become a stop.
        """
        import knowledge_core as kc
        from knowledge_staging_schedule import effective_schedule
        raw = (root/state_ref).read_bytes()
        state = json.loads(raw)
        k, workflow = state["execution"]["project_knowledge"], state["workflow_id"]
        boundary, retained = kc.pointer(root, workflow, k["outstanding_boundary"]), kc.pointer(root, workflow, k["intent"])
        self.assertEqual(boundary["execution_unit_id"], uid)

        def assert_clean(status):
            self.assertNotIn("post_writer_knowledge_debt", status)
            self.assertNotIn("post_writer_knowledge_debt", status["stop_recovery_assessment"])
            self.assertNotIn("current_result_observation_issue", status)
        assert_clean(recovery_status(root, state))
        code, detail = (("evidence_unusable", "Pending requires approved staging evidence") if doc is None else
                        ("unit_staging_invalid", "Pending permission differs from checked ordinary outcome"))
        with self.assertRaises(CheckError) as refused:
            kc.reconcile(root, workflow, k, retained, "result", boundary=boundary, pending=True, state=state,
                         ordinary_success=True)
        self.assertEqual((refused.exception.code, str(refused.exception)), (code, detail))
        self.assertFalse(hasattr(refused.exception, "observation"))
        schedule, _ = effective_schedule(root, state, retained)
        self.assertIsNone(kc.observation_stop(k, schedule, boundary, kc.closed(root, workflow, k), refused.exception, "result"))
        if doc is not None:
            saved = (root/doc).read_bytes()
            try:
                (root/doc).unlink()
                reopened = recovery_status(root, state)
                self.assertFalse((root/doc).exists())
            finally:
                (root/doc).write_bytes(saved)
            stop = reopened["post_writer_knowledge_debt"]
            self.assertEqual(reopened["stop_recovery_assessment"]["post_writer_knowledge_debt"], stop)
            self.assert_post_writer_assessment(stop, uid, doc)
            reference = self.retained_post_writer_reference(root, state)
            self.assertEqual({key: value for key, value in stop["evidence"].items() if key != "observation"}, reference)
            observation = stop["evidence"]["observation"]
            self.assertEqual((observation["phase"], observation["error"]["code"]), ("result", "core_boundary_invalid"))
            self.assertEqual(reopened["current_result_observation_issue"], observation["error"])
            self.assertIs(reopened["stop_recovery_assessment"]["transition_authorized"], False)
            self.assertEqual((root/state_ref).read_bytes(), raw)
            assert_clean(recovery_status(root, state))
            # CR-003 / VP-003: a failure while reading the LIVE registry (the production origin, never a hand-attached
            # observation) is an unavailable observation. It keeps its original code and detail, reaches both recovery keys
            # and the outstanding earlier-unit assessment, while an authority error under the same fault stays untagged.
            from test_check_knowledge_targets import INDEX
            saved_index = (root/INDEX).read_bytes() if (root/INDEX).exists() else None
            for label, damaged, detail in (
                    ("malformed", b"# Domain index\n\nno table here\n", "Missing Capability, Doc, Sources table"),
                    ("non_utf8", b"\xff\xfe\xfa not utf-8\n", "Index is not valid UTF-8")):
                with self.subTest(live_registry=label):
                    (root/INDEX).parent.mkdir(parents=True, exist_ok=True)
                    (root/INDEX).write_bytes(damaged)
                    try:
                        unavailable = recovery_status(root, state)
                        with self.assertRaises(CheckError) as authority:
                            kc.reconcile(root, workflow, k, retained, "result", boundary=boundary, pending=True,
                                         state=state, ordinary_success=True)
                        # Recovery is read-only: the damaged registry is still exactly what was injected (checked before restoring).
                        self.assertEqual((root/INDEX).read_bytes(), damaged)
                    finally:
                        if saved_index is None:
                            (root/INDEX).unlink()
                        else:
                            (root/INDEX).write_bytes(saved_index)
                    stop = unavailable["post_writer_knowledge_debt"]
                    self.assertEqual(unavailable["stop_recovery_assessment"]["post_writer_knowledge_debt"], stop)
                    self.assertEqual((stop["code"], stop["unit"], stop["obligations"], stop["safe_options"]),
                                     ("post_writer_knowledge_debt", uid, [], ["grant", "redirect", "replan", "cancel"]))
                    self.assertIn("Stop and ask", stop["diagnostic"])
                    self.assertNotIn("BLOCKED", stop["diagnostic"])
                    self.assertEqual((stop["blocked"], stop["automatic_grant"], stop["accepted_slot_unlocked"]),
                                     (False, False, False))
                    observation = stop["evidence"]["observation"]
                    self.assertEqual(observation, {"phase": "result", "status": "unavailable", "pending": [], "findings": [],
                                                   "error": {"code": "index_malformed", "detail": detail}})
                    self.assertEqual(stop["evidence"]["preflight_status"], "clean")
                    self.assertEqual(unavailable["current_result_observation_issue"], observation["error"])
                    self.assertIs(unavailable["stop_recovery_assessment"]["transition_authorized"], False)
                    self.assertEqual((authority.exception.code, str(authority.exception)),
                                     ("unit_staging_invalid", "Pending permission differs from checked ordinary outcome"))
                    self.assertFalse(hasattr(authority.exception, "observation"))
                    self.assertEqual((root/state_ref).read_bytes(), raw)
            assert_clean(recovery_status(root, state))
            # CR-003 / VP-001..004: the live TARGET reads of the same armed boundary. Each failure comes from the real
            # operation (invalid bytes, or a PermissionError at the target-only binary open / read_bytes), is never hand-tagged,
            # and reaches both recovery keys with the original code and detail.
            from test_check_knowledge_targets import REFUND
            from check_knowledge_targets import reconcile_intent
            from knowledge_staging_schedule import deferral_allowed, logical_migration
            self.assertIs(deferral_allowed(schedule, boundary), False)
            snapshot = copy.deepcopy(state)
            bad = b"\xffbad"
            with self.assertRaises(UnicodeDecodeError) as decoded:
                bad.decode("utf-8-sig")
            decode_detail = str(decoded.exception)
            fault_detail = str(PermissionError(errno.EACCES, "CR003 injected denial"))
            verified_schedule = effective_schedule(root, state, retained)

            def standalone():
                # The checker's own default: no core opt-in, so the raw exception type and the absence of any tag are kept.
                last, _ = kc.latest(root, workflow, k)
                args = argparse.Namespace(
                    workflow_id=workflow, intent=k["intent"]["ref"], intent_sha256=k["intent"]["sha256"],
                    verified_schedule=verified_schedule, loaded_intent=retained, phase="result", control_path=[],
                    dispatch_baseline=boundary["baseline"]["ref"], dispatch_baseline_sha256=boundary["baseline"]["sha256"],
                    allow_pending=False, dispatch_id=boundary["dispatch_id"], previous_result=(last or {}).get("ref"),
                    previous_result_sha256=(last or {}).get("sha256"), review_receipt=None, review_receipt_sha256=None)
                reconcile_intent(root, args, {"outcome": "passed", "findings": [], "transition_authorized": False},
                                 observe_policy_drift=False,
                                 logical_context=(boundary, True, logical_migration(kc.pointer(root, workflow, k["plan_check"]))))

            conflict = {"code": "registry_conflict", "capability": REFUND, "path": INDEX,
                        "detail": "Actual row is neither baseline nor approved final row"}
            outstanding = {"code": "registry_operation_pending", "capability": REFUND, "path": INDEX,
                           "detail": "Approved registry operation outstanding"}

            def held():
                return {path: (root/path).read_bytes() if (root/path).exists() else None for path in (doc, INDEX)}

            def unreadable(label, detail, *, op=None, damage=None, findings=(), pending=(), status="unavailable",
                           delta_error=None, raw_type):
                def window():
                    return self.target_fault(root/doc, op) if op else contextlib.nullcontext({"hits": 0, "error": None})
                with self.subTest(unreadable_target=label):
                    saved = {path: (root/path).read_bytes() for path in (doc, INDEX)}
                    try:
                        if damage:
                            damage()
                        damaged = held()
                        if damage:
                            self.assertNotEqual(damaged, saved)
                        with window() as hits:
                            first, second = recovery_status(root, state), recovery_status(root, state)
                            with self.assertRaises(CheckError) as direct:
                                kc.reconcile(root, workflow, k, retained, "result", boundary=boundary, pending=False,
                                             state=state, ordinary_success=True)
                            reached = hits["hits"]
                            with self.assertRaises(CheckError) as authority:
                                kc.reconcile(root, workflow, k, retained, "result", boundary=boundary, pending=True,
                                             state=state, ordinary_success=True)
                            # Authority is refused before any live read: the fault was not reached again.
                            self.assertEqual(hits["hits"], reached)
                        with window() as plain_hits, self.assertRaises(raw_type) as plain:
                            standalone()
                        # Recovery is read-only: the damaged document/registry bytes (or absence) are exactly what was
                        # injected, checked before restoration and outside every fault window.
                        self.assertEqual(held(), damaged)
                    finally:
                        for path, data in saved.items():
                            (root/path).write_bytes(data)
                    if op:
                        self.assertGreaterEqual(hits["hits"], 1, "the intended operation was never reached")
                        self.assertGreaterEqual(plain_hits["hits"], 1)
                    self.assertEqual(first, second)
                    stop = first["post_writer_knowledge_debt"]
                    self.assertEqual(first["stop_recovery_assessment"]["post_writer_knowledge_debt"], stop)
                    self.assertEqual((stop["code"], stop["unit"], stop["safe_options"]),
                                     ("post_writer_knowledge_debt", uid, ["grant", "redirect", "replan", "cancel"]))
                    self.assertIn("Stop and ask", stop["diagnostic"])
                    self.assertNotIn("BLOCKED", stop["diagnostic"])
                    self.assertEqual((stop["blocked"], stop["automatic_grant"], stop["accepted_slot_unlocked"]),
                                     (False, False, False))
                    error = {"code": "input_unreadable", "detail": detail}
                    expected_findings, expected_pending = list(findings), list(pending)
                    # Writer receipt, boundary and preflight pointers are the retained fixture's; the observation keeps
                    # the ORIGINAL ordered rows (code, capability, path, detail) and the deduplicated obligations.
                    self.assertEqual(stop["evidence"], {**reference, "observation": {
                        "phase": "result", "status": status, "pending": expected_pending,
                        "findings": expected_findings, "error": error}})
                    self.assertEqual(stop["obligations"],
                                     [*expected_findings, *(item for item in expected_pending if item not in expected_findings)])
                    self.assertEqual(first["current_result_observation_issue"], error)
                    self.assertEqual(first["stop_recovery_assessment"]["current_result_observation_issue"], error)
                    for key in ("transition_authorized", "release_authorized", "successor_authorized", "retry_safe"):
                        self.assertIs(first["stop_recovery_assessment"][key], False)
                    if delta_error is None:
                        self.assertIsInstance(first["unreconciled_paths"], list)
                        self.assertNotIn("delta_error", first)
                    else:
                        self.assertIsNone(first["unreconciled_paths"])
                        self.assertEqual(first["delta_error"], delta_error)
                    failure = direct.exception
                    self.assertEqual((failure.code, str(failure), failure.path, failure.exit_code),
                                     ("input_unreadable", detail, doc, 2))
                    if op:
                        self.assertIs(failure.__cause__, hits["error"])
                    else:
                        self.assertIsInstance(failure.__cause__, UnicodeDecodeError)
                    self.assertEqual(failure.observation, {"findings": expected_findings, "pending": expected_pending})
                    self.assertEqual((authority.exception.code, str(authority.exception)),
                                     ("unit_staging_invalid", "Pending permission differs from checked ordinary outcome"))
                    self.assertFalse(hasattr(authority.exception, "observation"))
                    self.assertNotIsInstance(plain.exception, CheckError)
                    self.assertFalse(hasattr(plain.exception, "observation"))
                    self.assertEqual(str(plain.exception), detail)
                    self.assertEqual((root/state_ref).read_bytes(), raw)
                    self.assertEqual(state, snapshot)
                    assert_clean(recovery_status(root, state))

            def bad_target():
                (root/doc).write_bytes(bad)

            def conflicting_row():
                bad_target()
                text = (root/INDEX).read_text(encoding="utf-8")
                rows = [line[:-2] + ", conflicting/** |\n" if line.startswith(f"| {REFUND} |") else line
                        for line in text.splitlines(keepends=True)]
                self.assertNotEqual("".join(rows), text)
                (root/INDEX).write_text("".join(rows), encoding="utf-8")

            def missing_registry():
                bad_target()
                (root/INDEX).unlink()

            unreadable("invalid_utf8_target", decode_detail, damage=bad_target, raw_type=UnicodeDecodeError)
            unreadable("denied_candidate_open", fault_detail, op="open", delta_error=fault_detail, raw_type=PermissionError)
            unreadable("denied_target_read", fault_detail, op="read", raw_type=PermissionError)
            unreadable("registry_conflict_kept", decode_detail, damage=conflicting_row, findings=(conflict,),
                       status="failed", raw_type=UnicodeDecodeError)
            unreadable("missing_registry_kept", decode_detail, damage=missing_registry,
                       pending=(outstanding,), status="pending", raw_type=UnicodeDecodeError)

    @contextlib.contextmanager
    def target_fault(self, target, op, active=lambda: True):
        """CR-003 / VP-002: a PermissionError at one real operation on exactly `target`; every other call is forwarded.

        `op` "open" is the binary open of the candidate hash (`Path.open("rb")`), "read" the later `Path.read_bytes()`.
        Yields the injected error and the `hits` count of the intended operation, so a different refusal never counts.
        """
        name = "open" if op == "open" else "read_bytes"
        original = getattr(Path, name)
        fault = {"hits": 0, "error": PermissionError(errno.EACCES, "CR003 injected denial")}

        def denied(path, *args, **kwargs):
            if Path(path) == target and active() and (op == "read" or (args == ("rb",) and not kwargs)):
                fault["hits"] += 1
                raise fault["error"]
            return original(path, *args, **kwargs)

        with patch.object(Path, name, denied):
            yield fault

    def s3b_early_settlement_fault(self, root, state_ref, request, doc, uid):
        """CR-003 / VP-002: a real claimed earlier-unit settlement whose FIRST dispatch comparison cannot open the target.

        The binary-open fault is scoped to core's `changed_paths_v2` call (the only one in `_resolve`), which is forwarded
        to the real function. Reconciliation must never run; the refusal is the post-writer stop with the original error
        and clean preflight, and nothing (state, claim, accounting) changes.
        """
        import knowledge_core as kc
        before = (root/state_ref).read_bytes()
        inside, seen, reconciles = {"now": False}, {"calls": 0, "failed": None}, []
        real_changed, real_reconcile = kc.changed_paths_v2, kc.reconcile

        def probe(*args, **kwargs):
            seen["calls"] += 1
            inside["now"] = True
            try:
                return real_changed(*args, **kwargs)
            except CheckError as exc:
                seen["failed"] = seen["failed"] or exc
                raise
            finally:
                inside["now"] = False

        def counted(*args, **kwargs):
            reconciles.append(args)
            return real_reconcile(*args, **kwargs)

        with (self.target_fault(root/doc, "open", lambda: inside["now"]) as hits,
              patch.object(kc, "changed_paths_v2", probe), patch.object(kc, "reconcile", counted),
              self.assertRaises(CheckError) as refused):
            publish_update(root, state_ref, sha256(before), "finalize-return", request)
        stop = refused.exception
        detail = str(hits["error"])
        self.assertEqual((seen["calls"], reconciles), (1, []))
        self.assertGreaterEqual(hits["hits"], 1, "the settlement dispatch comparison never reached the target open")
        failed = seen["failed"]
        self.assertEqual((failed.code, str(failed), failed.path, failed.exit_code), ("input_unreadable", detail, doc, 2))
        self.assertIs(failed.__cause__, hits["error"])
        self.assertIs(stop.__cause__, failed)
        assessment = json.loads(str(stop).split(" Assessment: ", 1)[1])
        self.assertEqual(assessment, stop.assessment)
        self.assertEqual((stop.code, assessment["unit"], assessment["obligations"]), ("post_writer_knowledge_debt", uid, []))
        self.assertEqual({key: value for key, value in assessment["evidence"].items() if key != "observation"},
                         self.retained_post_writer_reference(root, json.loads(before)))
        self.assertIn("Stop and ask", str(stop))
        self.assertNotIn("BLOCKED", str(stop))
        self.assertEqual(assessment["evidence"]["observation"],
                         {"phase": "result", "status": "unavailable", "pending": [], "findings": [],
                          "error": {"code": "input_unreadable", "detail": detail}})
        self.assertEqual(assessment["evidence"]["preflight_status"], "clean")
        self.assertEqual((assessment["blocked"], assessment["automatic_grant"], assessment["accepted_slot_unlocked"]),
                         (False, False, False))
        self.assertEqual((root/state_ref).read_bytes(), before)

    def assert_post_writer_assessment(self, assessment, unit, doc):
        self.assertEqual((assessment["code"], assessment["unit"]), ("post_writer_knowledge_debt", unit))
        self.assertIn("Stop and ask", assessment["diagnostic"])
        self.assertNotIn("BLOCKED", assessment["diagnostic"])
        codes = {item["code"] for item in assessment["obligations"]}
        self.assertIn("completed_obligation_rolled_back", codes)
        target = [item for item in assessment["obligations"] if item["code"] == "target_doc_pending"]
        self.assertEqual([(item["path"], bool(item["capability"])) for item in target], [(doc, True)])
        self.assertEqual(assessment["safe_options"], ["grant", "redirect", "replan", "cancel"])
        self.assertEqual((assessment["blocked"], assessment["automatic_grant"], assessment["accepted_slot_unlocked"]),
                         (False, False, False))
        observed = assessment["evidence"]["observation"]
        self.assertIn(observed["status"], ("failed", "pending"))
        # A preflight-phase observation is the preflight itself and is never reported clean; a result-phase
        # observation follows the clean retained preflight.
        self.assertEqual(assessment["evidence"]["preflight_status"],
                         observed["status"] if observed["phase"] == "preflight" else "clean")
        self.assertIsNotNone(assessment["evidence"]["writer"]["dispatch"])
        return assessment

    def s3b_unit_child_scenario(self, root, *, boundary, slot_a, ret, ordinary, corrected):
        """GAP-VP002-child-grant on unit B's slot. Returns the number of charged children (3)."""
        from knowledge_runtime import correction_assessment
        fx = SLifecycle(self, root=root)
        key = "max_recovery_dispatches_per_workflow"
        slot = boundary["slot_id"]
        did = boundary["dispatch_id"]
        policy, before = fx.projection()
        self.assertEqual(policy["effective"][key], 1)
        self.assertNotEqual(slot, slot_a)
        rid = before["open_roots"][0]
        # Accepted A and an idle root: no spend anywhere yet.
        self.assertEqual((before["workflow_spend"], before["roots"][rid]["rounds"], before["slot_spend"][slot_a]["corrections"]),
                         (0, 0, 0))
        self.assertEqual((before["pending_checkpoint_root_ids"], before["stop_reasons"]), ([], []))

        def child(**options):
            return fx.child(roots=(rid,), ret=ret, ordinary=ordinary, **options)

        def charged(view, n, grants=0):
            """n children spent exactly n workflow units, root rounds and slot corrections; A's slot is untouched.

            Only a recorded grant opens a new observation window (once each); children, units and replay never do.
            """
            self.assertEqual((view["workflow_spend"], view["roots"][rid]["rounds"], view["slot_spend"][slot]["corrections"]),
                             (n, n, n))
            self.assertEqual(view["slot_spend"][slot_a], before["slot_spend"][slot_a])
            self.assertEqual((view["window"], view["pending_checkpoint_root_ids"]), (before["window"] + grants, []))

        # First real child: charged once on B's slot; the unchanged malformed return is a failed correction.
        first = child(expect="correction_failed")
        _, one = fx.projection()
        charged(one, 1)
        self.assertEqual(one["window_id"], before["window_id"])
        self.assertEqual(one["stop_reasons"], ["workflow_exhausted"])
        # Publication and replay do not double count: a second process, a reopened projection and a duplicate commit agree.
        self.assertEqual(fx.fresh_verify(), {"ok": True})
        self.assertEqual(SLifecycle(self, root=root).projection()[1], one)
        committed = fx.state_bytes()
        self.assertEqual(fx.publish("correction-commit", {"resolution": first.resolution_ref})["outcome"],
                         "correction_already_committed")
        self.assertEqual(fx.state_bytes(), committed)
        self.assertEqual(fx.projection()[1], one)

        # Stop before excess: the total is spent, so the next child is refused before any dispatch or charge.
        status = correction_assessment(fx.root, fx.state())
        self.assertEqual((status["stop_reasons"], status["workflow"]), (["workflow_exhausted"], {"spend": 1, "limit": 1, "remaining": 0}))
        self.assertNotIn("record-correction-decision:continuation", status["options"])
        with self.assertRaises(CheckError) as stop:
            child(settle=False)
        self.assertEqual(stop.exception.code, "correction_grant_required")
        self.assertIn("workflow_exhausted", str(stop.exception))
        self.assertEqual(fx.state_bytes(), committed)
        self.assertEqual(fx.projection()[1], one)

        # An exact recorded user grant; a different old limit is refused. Then the next correction is really dispatched.
        wrong, _ = fx.grant("g-b-wrong-old", [{"scope": "workflow", "id": fx.workflow, "key": key, "old": 2, "increment": 1, "new": 3}])
        fx.refused("extend-retry-budget", {"extension": wrong})
        row = {"scope": "workflow", "id": fx.workflow, "key": key, "old": 1, "increment": 1, "new": 2}
        grant, receipt = fx.grant("g-b-1", [row])
        self.assertEqual(receipt["stop_reasons"], ["workflow_exhausted"])
        self.assertEqual(fx.publish("extend-retry-budget", {"extension": grant})["outcome"], "retry_budget_extended")
        _, granted = fx.projection()
        self.assertEqual((granted["workflow_spend"], granted["limits"]["workflow"]), (1, {key: 2}))
        self.assertEqual(granted["window"], before["window"] + 1)          # the grant itself opens one new window
        second = child(expect="correction_failed")
        self.assertEqual(second.boundary["dispatch_id"], f"{did}-c2")
        _, two = fx.projection()
        charged(two, 2, grants=1)
        self.assertEqual(two["window_id"], granted["window_id"])
        self.assertEqual(SLifecycle(self, root=root).projection()[1], two)

        # The second stop: the granted unit is spent, so the next correction needs a new, exact grant.
        after_second = fx.state_bytes()
        self.assertEqual(correction_assessment(fx.root, fx.state())["stop_reasons"], ["workflow_exhausted"])
        with self.assertRaises(CheckError) as again:
            child(settle=False)
        self.assertEqual(again.exception.code, "correction_grant_required")
        self.assertEqual(fx.state_bytes(), after_second)
        grant2, _ = fx.grant("g-b-2", [{**row, "old": 2, "new": 3}])
        self.assertEqual(fx.publish("extend-retry-budget", {"extension": grant2})["outcome"], "retry_budget_extended")
        third = child(edit=corrected, expect="corrected")
        _, three = fx.projection()
        self.assertEqual((three["workflow_spend"], three["roots"][rid]["rounds"], three["slot_spend"][slot]["corrections"]),
                         (3, 3, 3))
        self.assertEqual((three["window"], three["slot_spend"][slot_a]), (before["window"] + 2, before["slot_spend"][slot_a]))
        lineage = fx.knowledge()["correction_lineage"][did]
        self.assertEqual([pointer_["boundary"] for pointer_ in lineage],
                         [first.ref, second.ref, third.ref])
        self.assertEqual(fx.fresh_verify(), {"ok": True})
        self.assertEqual(sha256((root / ret["ref"]).read_bytes()), sha256(corrected))
        return 3

    # --- Slice 3b PRE representatives (isolated S, no capture; the S writer switch is patched only here) ---
    @staticmethod
    def s3b_unit(index, dependencies, paths, handover=None, *, revalidate=False):
        return (f"  - unit_id: TASK-00{index}\n    state: IMPLEMENTATION\n    role: implementer\n    required: true\n"
                f"    dependencies: [{', '.join(dependencies)}]\n    change_ids: [CHG-00{index}]\n"
                f"    paths: [{', '.join(paths)}]\n"
                + (f"    handover_paths: [{handover}]\n" if handover else "")
                + ("    allow_dependency_revalidation: true\n" if revalidate else ""))

    def s3b_plan_check(self, units, paths):
        """Real plan check of a fresh no-capture plan on the really bootstrapped isolated S profile."""
        from test_check_knowledge_targets import fence
        verification = "tests/test_s3b.py"
        plan = ".agents/plans/s3b/implementation.md"
        verification_plan = ".agents/plans/s3b/verification.md"
        with patch("workflow_definition.S_PROFILE_WRITER_ENABLED", True):
            fx = self.s_fixture()
            fx.ws.write(verification_plan, "# Verification plan\n\nVP-001 fixture acceptance.\n")
            fx.ws.write(plan, "# fixture change\nREQ-001 VP-001 TASK-001\n" + fence("execution_units:\n" + units)
                        + "\n" + fence("knowledge_bootstrap: false\nknowledge_targets: []\nno_knowledge_rationale:\n"
                                       "  - capability: unmapped\n    code: no_capability\n    capture_class: mechanical\n"
                                       f"    paths: [{', '.join(paths + [verification])}]\n    note: Mechanical fixture.\n"))
            subprocess.run(["git", "add", "-f", "--", plan], cwd=fx.root, check=True, capture_output=True)
            fx.ws.commit("plan fixture")
            state = {**fx.state, "current_state": "PLAN_REVIEW",
                     "artifacts": {"implementation_plan": plan, "verification_plan": verification_plan},
                     "approval": {"status": "approved", "knowledge_approval_ref": "fixture-approval",
                                  "approved_scope": paths, "approved_verification_scope": [verification]}}
            scope = fx.save("scope.json", make_scope_check(fx.root, fx.workflow, plan,
                            fx.state["execution"]["project_knowledge"]["policy"]["sha256"],
                            paths + [verification], state["artifacts"], [plan], None))
            return plan_check(fx.root, state, {"scope_check": scope})

    def test_s3b_pre_o001_fresh_no_capture_s_plan_admits_ordered_three_owner_chain(self):
        """PRE-O-001 / REQ-001,007,008: a direct explicit A -> B -> C chain on one path is admitted; a missing hop is refused."""
        shared, own = "src/shared.py", "src/a.py"
        chain = (self.s3b_unit(1, [], [shared, own]) + self.s3b_unit(2, ["TASK-001"], [shared], shared)
                 + self.s3b_unit(3, ["TASK-002"], [shared], shared))
        with self.subTest(case="explicit direct three-owner chain"):
            admitted = self.s3b_plan_check(chain, [shared, own])
            self.assertEqual(admitted["findings"], [])
            self.assertNotEqual(admitted["outcome"], "failed")
            self.assertEqual([u["unit_id"] for u in admitted["execution_unit_projection"]["units"]],
                             ["TASK-001", "TASK-002", "TASK-003"])
        with self.subTest(case="middle handover removed"):
            gapped = (self.s3b_unit(1, [], [shared, own]) + self.s3b_unit(2, ["TASK-001"], [shared])
                      + self.s3b_unit(3, ["TASK-002"], [shared], shared))
            refused = self.s3b_plan_check(gapped, [shared, own])
            self.assertEqual(refused["outcome"], "failed")
            self.assertIn("execution_unit_projection_invalid", [f["code"] for f in refused["findings"]])

    def s3b_admission(self, units_text, paths):
        """The bound-plan admission decision for the real S knowledge fragment (no capture, fresh)."""
        from knowledge_execution_units import projection, require_supported_execution
        with patch("workflow_definition.S_PROFILE_WRITER_ENABLED", True):
            fx = self.s_fixture()
            plan = {"workflow_id": fx.workflow, "plan_digest": "a" * 64, "outcome": "enabled_no_capture_required",
                    "previous_intent_digest": None,
                    "execution_unit_projection": projection(("```yaml\nexecution_units:\n" + units_text + "```\n").encode(), paths)}
            # Fixture validity: the same plan is supported on the unprofiled lane.
            require_supported_execution({}, plan, {"staging_schedule": None})
            try:
                require_supported_execution(fx.state["execution"]["project_knowledge"], plan, {"staging_schedule": None})
            except CheckError as refusal:
                self.fail("S refused a fresh checked no-capture unit plan: %s: %s" % (refusal.code, refusal))
        return fx

    def test_s3b_pre_o002_sequential_units_start_on_own_slot_and_charge_only_their_correction(self):
        """PRE-O-002 / REQ-002,003,004,010: after accepted A, B starts initial on another slot; one settled B correction is one B charge."""
        import knowledge_core as core
        from knowledge_retry_policy import replay
        units = self.s3b_unit(1, [], ["src/a.py"]) + self.s3b_unit(2, ["TASK-001"], ["src/b.py"])
        with self.subTest(case="S admits the sequential unit plan"):
            self.s3b_admission(units, ["src/a.py", "src/b.py"])
        with patch("workflow_definition.S_PROFILE_WRITER_ENABLED", True):
            fx = self.s_fixture()
            head, root_id = self.s_classify(fx)
            state = {"workflow_id": "w", "current_state": "IMPLEMENTATION",
                     "history": [{"sequence": 1, "from_state": "PRE_IMPLEMENT_TESTING", "to_state": "IMPLEMENTATION"}]}
            slot_a, slot_b = (core.logical_slot(state, "b" * 64, execution_unit_id=uid, role="implementer")
                              for uid in ("TASK-001", "TASK-002"))
            self.assertNotEqual(slot_a, slot_b)
            records = []
            common = dict(role="implementer", stage="IMPLEMENTATION")
            self.s_dispatch(fx, records, "a-1", slot=slot_a, outcome="accepted", disposition="accepted", **common)
            self.s_dispatch(fx, records, "b-1", slot=slot_b, outcome="failed", disposition="accepted", **common)
            self.s_dispatch(fx, records, "b-2", slot=slot_b, roots=(root_id,), outcome="accepted",
                            disposition="accepted", **common)
            first_b = records[1][0]
            self.assertEqual((first_b["attempt"], first_b["retry_reservation"]["category"]), (1, "initial"))
            view = replay(fx.policy, records)
            self.assertEqual(view["slots"][slot_a]["corrections"], 0)
            self.assertEqual((view["slots"][slot_b]["dispatches"], view["slots"][slot_b]["corrections"]), (2, 1))
            self.assertEqual(view["workflow_recovery"], 1)
            self.assertEqual(replay(fx.policy, copy.deepcopy(records)), view)

    def test_s3b_pre_o004_shared_opt_in_repair_plan_is_admitted_for_s(self):
        """PRE-O-004 / REQ-003,006,007,008,010: the A -> B shared path with an opted-in B repair is a supported S plan.

        The retained editor sequence A -> B -> B (repair) has no observable surface until the implementation
        names it (design A-4); the final TESTING gate (VP-006) reads it after a real failed POST.
        """
        units = (self.s3b_unit(1, [], ["src/shared.py"]) +
                 self.s3b_unit(2, ["TASK-001"], ["src/shared.py"], "src/shared.py", revalidate=True))
        self.s3b_admission(units, ["src/shared.py"])

    def test_s3b_vp002_targeted_first_unit_attempt_is_charged_once_and_workflow_limit_stops(self):
        """VP-002 / REQ-002,003,010: a targeted first B attempt is a correction (not free), never charges A's slot,
        replays unchanged, and a further targeted attempt past the shared workflow total is refused."""
        import knowledge_core as core
        from knowledge_retry_policy import replay
        with patch("workflow_definition.S_PROFILE_WRITER_ENABLED", True):
            fx = self.s_fixture(workflow_limit=1)
            head, root_id = self.s_classify(fx)
            state = {"workflow_id": "w", "current_state": "IMPLEMENTATION",
                     "history": [{"sequence": 1, "from_state": "PRE_IMPLEMENT_TESTING", "to_state": "IMPLEMENTATION"}]}
            slot_a, slot_b = (core.logical_slot(state, "b" * 64, execution_unit_id=uid, role="implementer")
                              for uid in ("TASK-001", "TASK-002"))
            records, common = [], dict(role="implementer", stage="IMPLEMENTATION")
            self.s_dispatch(fx, records, "a-1", slot=slot_a, outcome="accepted", disposition="accepted", **common)
            self.s_dispatch(fx, records, "b-1", slot=slot_b, roots=(root_id,), outcome="failed",
                            disposition="accepted", **common)
            self.assertEqual(records[1][0]["retry_reservation"]["category"], "correction")
            view = replay(fx.policy, records)
            self.assertEqual(view["slots"][slot_a]["corrections"], 0)
            self.assertEqual((view["slots"][slot_b]["dispatches"], view["slots"][slot_b]["corrections"]), (1, 1))
            self.assertEqual(view["workflow_recovery"], 1)
            self.assertEqual(replay(fx.policy, copy.deepcopy(records)), view)
            with self.assertRaises(CheckError):
                self.s_dispatch(fx, records, "b-2", slot=slot_b, roots=(root_id,), outcome="accepted",
                                disposition="accepted", **common)
            self.assertEqual(len(records), 2)

    def test_w06_staged_post_repair_dependency_revalidation(self):
        for shared in (False,True):
            with self.subTest(shared=shared):
                self.exercise_disabled_intent(multi_unit=True,post_repair="revalidate",
                                              staged_repair=True,shared_handover=shared)

    def test_w06_migrated_logical_post_repair_dependency_revalidation(self):
        for shared in (False,True):
            with self.subTest(shared=shared):
                self.exercise_disabled_intent(multi_unit=True,post_repair="revalidate",
                    staged_repair=True,shared_handover=shared,migrated_repair=True)

    def exercise_disabled_intent(self, *, recovery=False,veto=False,registry_conflict=False,multi_unit=False,
                                 shared_handover=False,post_repair=None,independent_units=False,staged_repair=False,
                                 migrated_repair=False, s_profile=False, s_tester_retry=False, s_unit_child=False):
        if s_unit_child:
            self.assertTrue(s_profile and multi_unit and not (shared_handover or post_repair or independent_units))
        if s_profile:
            # Isolated S (REQ-001 lane): only the fixture S switch is patched, in-process and for child CLIs.
            enabled = s_writer_enabled()
            enabled.__enter__()
            self.addCleanup(enabled.__exit__, None, None, None)
        if migrated_repair:
            self.assertTrue(staged_repair and post_repair)
        if staged_repair:
            self.assertTrue(multi_unit and post_repair and not independent_units)
        if independent_units:
            self.assertTrue(multi_unit and not shared_handover and not post_repair)
        for name in (("wf_feature_development",) if recovery or registry_conflict or multi_unit else
                     ("wf_feature_development", "wf_bug_resolving", "wf_quick_update")):
            with self.subTest(workflow=name):
                ws = Workspace(self, index=False)
                root = ws.root
                with (root / ".git/info/exclude").open("a", encoding="utf-8") as handle:
                    handle.write("\n.agents/orchestration/runtime/\n")
                workflow = WORKFLOW_ID
                folder = f".agents/orchestration/runtime/{workflow}-evidence/"
                def save(ref, value):
                    raw = canonical_bytes(value)
                    ws.write(ref, raw.decode("utf-8"))
                    return {"ref": ref, "sha256": sha256(raw)}
                plan = ".agents/plans/b07/implementation.md"
                source = "src/refund/new.py"
                verification = "tests/test_refund.py"
                plan_text = "# fixture change\nREQ-001 VP-001 TASK-001\n"
                second_source = "src/refund/second.py"
                reuse_path = "tests/existing_refund.py"
                # VP-004 / CR-006: a TRACKED private path of the second unit (committed with the plan fixture).
                tracked_private = "src/refund/tracked.py"
                private_paths = [tracked_private] if s_profile and shared_handover else []
                knowledge_paths=[]
                staging_ref=None
                if staged_repair:
                    from test_check_knowledge_targets import INDEX,DOCS,REFUND,INDEX_HEAD,fence
                    from knowledge_staging_schedule import UNIT_SCHEDULE_CONTRACT,UNIT_DEADLINE
                    doc=DOCS[REFUND]
                    knowledge_paths=[INDEX,doc]
                    sources="src/refund/**, tests/**"
                    plan_text+="\n"+fence("knowledge_bootstrap: true\nknowledge_targets:\n"
                        f"  - capability: {REFUND}\n    doc: {doc}\n"
                        "    operation: create\n    capture_class: new_capability\n    tasks: [TASK-002]\n"
                        "knowledge_registry_changes:\n"
                        f"  - capability: {REFUND}\n    doc: {doc}\n"
                        f"    operation: register\n    sources: [{sources}]\n    tasks: [TASK-002]\n")
                    staging_ref=save(folder+"logical-staging.json",{"contract":UNIT_SCHEDULE_CONTRACT,
                        "writer_unit_id":"TASK-002","allowed_before_writer_units":["TASK-001"],
                        "allowed_before_writer_checkpoints":["PRE_IMPLEMENT_TESTING"],
                        "must_reconcile_by":UNIT_DEADLINE})["ref"]
                if multi_unit:
                    ws.write(reuse_path, "# existing read-only verification\n")
                    subprocess.run(["git", "add", "--", reuse_path], cwd=root, check=True, capture_output=True)
                    for private in private_paths:
                        ws.write(private, "# tracked private original\n")
                        subprocess.run(["git", "add", "--", private], cwd=root, check=True, capture_output=True)
                    plan_text += ("\n```yaml\nexecution_units:\n"
                                  "  - unit_id: TASK-001\n    state: IMPLEMENTATION\n    role: implementer\n"
                                  "    required: true\n    dependencies: []\n    change_ids: [CHG-001]\n"
                                  "    paths: [" + source + "]\n"
                                  "    reuse_only_paths: [" + reuse_path + "]\n"
                                  "  - unit_id: TASK-002\n    state: IMPLEMENTATION\n    role: implementer\n"
                                  "    required: true\n    dependencies: [TASK-001]\n    change_ids: [CHG-002]\n"
                                  "    paths: [" + ", ".join([second_source]+private_paths+([source] if shared_handover else [])+knowledge_paths) + "]\n"
                                  + ("    handover_paths: [" + source + "]\n" if shared_handover else "")
                                  + ("    allow_dependency_revalidation: true\n" if post_repair else "") + "```\n")
                    if independent_units:
                        plan_text=plan_text.replace("dependencies: [TASK-001]","dependencies: []")
                ws.write(plan, plan_text)
                orch = root / ".agents/orchestration"
                shutil.copytree(REPO_ROOT / ".agents/orchestration" / name, orch / name, dirs_exist_ok=True)
                shutil.copy2(REPO_ROOT / ".agents/orchestration/runtime-state.common.schema.json", orch)
                for slot in ("spec", "tasks", "verification_plan"):
                    ws.write(f".agents/plans/b07/{slot}.md", "REQ-001 VP-001 TASK-001\n")
                ws.write(".agents/plans/b07/implementation-report.md", "fixture actual implementation report\n")
                shutil.copytree(REPO_ROOT / DATA_REL, root / DATA_REL, dirs_exist_ok=True)
                (root / GATE).parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(REPO_ROOT / GATE, root / GATE)
                subprocess.run(["git", "add", "-f", "--", plan], cwd=root, check=True, capture_output=True)
                ws.commit("plan fixture")
                if not staged_repair:
                    ws.write(".agents/project-knowledge.json", '{"mode":"opt_in"}' if registry_conflict else '{"mode":"disabled"}')
                status = {}
                status_preview(root, argparse.Namespace(policy_snapshot=None), status)
                policy = save(folder+"knowledge-policy.json", status["policy_snapshot"])
                s_knowledge = None
                if s_profile:
                    s_knowledge = self.s_bootstrapped_knowledge(ws, name, workflow, workflow_limit=1 if s_unit_child else None)
                    policy = s_knowledge["policy"]
                artifacts = {"implementation_plan": plan}
                approval = {"status": "approved", "knowledge_approval_ref": "fixture-approval",
                            "approved_scope": ([source, second_source]+private_paths+knowledge_paths) if multi_unit else [source],
                            "approved_verification_scope": [verification, reuse_path] if multi_unit else [verification]}
                state_ref = f".agents/orchestration/runtime/{workflow}.json"
                planning = {"wf_feature_development": "PLANNING", "wf_bug_resolving": "FIX_PLANNING",
                            "wf_quick_update": "QUICK_PLANNING"}[name]
                model_text = (orch / name / "state-model.md").read_text(encoding="utf-8")
                template = json.loads(re.search(r"## Runtime state template[\s\S]*?```json\n([\s\S]*?)\n```", model_text).group(1))
                template.update(workflow_id=workflow, workflow_definition_version=6,
                                active_agent=model(root, name)[0][planning][0], status="running")
                template["approval"].update(approval, required=True)
                template["execution"].update(project_knowledge=s_knowledge or fragment(policy))
                template["metadata"]["updated_at"] = "2026-10-24T12:00:00+00:00"
                template["artifacts"].update(artifacts)
                for slot in ("spec", "tasks", "verification_plan"):
                    template["artifacts"][slot] = f".agents/plans/b07/{slot}.md"
                template["artifacts"]["implementation_report"] = ".agents/plans/b07/implementation-report.md"
                template["artifacts"]["pre_test_execution_plan"] = folder+"pre-plan.json"
                template["artifacts"]["test_execution_plan"] = folder+"test-plan.json"
                save(folder+"pre-baseline.json", [])
                save(folder+"pre-plan.json", {"verification_plan_ref": template["artifacts"]["verification_plan"],
                    "source_snapshot_ref": folder+"pre-baseline.json",
                    "obligations": [{"requirement_or_case_ids": ["REQ-001", "VP-001"], "expected_result": "fixture"}]})
                save(folder+"test-plan.json", {"selected_cases": {"direct": ["VP-001"], "impacted_regression": [], "conditional": []},
                    "unresolved_cases": [], "source_change_ref": template["artifacts"]["implementation_report"]})
                # Enter PLAN_REVIEW through the actual publishers, then bind the
                # checked plan under recorded ordinary approval (v6 C1 route).
                state = copy.deepcopy(template)
                state.update(current_state=planning)
                state["approval"].update(required=False, status="not_required")
                save(state_ref, state)
                owner = "a" * 64
                if s_profile:
                    from knowledge_lifecycle import BINDING
                    # Explicit fixture binding, before any intent provenance; never a real OMP session.
                    save(BINDING, {"contract": "knowledge-core-session-binding/v1", "workflow_id": workflow,
                                   "state_ref": state_ref, "workspace": str(root.resolve()), "session_sha256": owner})
                scope = save(folder+"scope.json", make_scope_check(root, workflow, plan, policy["sha256"],
                             approval["approved_scope"] + approval["approved_verification_scope"], artifacts, [plan], staging_ref))
                semantic = plan_check(root, state, {"scope_check": scope})
                self.assertEqual(semantic["outcome"], "passed" if staged_repair else "not_enabled",semantic)
                checked = save(folder+"plan-check.json", semantic)
                edge = next(e for e in model(root, name)[1] if e[0] == planning and e[3] == "PLAN_REVIEW")
                decision = {"contract": "orchestrator-transition-decision/v1", "workflow_id": workflow,
                            "from_state": planning, "event": edge[1], "to_state": "PLAN_REVIEW", "guard": edge[2],
                            "rationale": "fixture reviewed mechanical scope", "evidence": [checked],
                            "plan_check": checked}
                before = save(state_ref, state)
                publish_transition(root, state_ref, before["sha256"],
                    {"event": edge[1], "target": "PLAN_REVIEW",
                     "decision": save(folder+"plan-review-entry.json", decision)})
                state = json.loads((root / state_ref).read_text(encoding="utf-8"))
                approved_state = copy.deepcopy(state)
                approved_state["approval"].update(approval, required=True)
                before = save(state_ref, state)
                publish_transition(root, state_ref, before["sha256"],
                    {"candidate": save(folder+"ordinary-approval.json", approved_state)}, update=True)
                state = json.loads((root / state_ref).read_text(encoding="utf-8"))
                baseline = save(folder+"aggregate.json", capture_v2_baseline(root))
                req = {"plan_check": checked, "baseline": baseline}
                intent = bind_checked(root, state, req)
                self.assertEqual(intent["outcome"], "passed" if staged_repair else "not_enabled",intent)
                req["intent"] = save(folder+"intent.json", intent["knowledge_intent"])
                original = save(state_ref, state)
                if registry_conflict:
                    from test_check_knowledge_targets import INDEX, INDEX_HEAD
                    policy_raw = (root / policy["ref"]).read_bytes()
                    intent_raw = (root / req["intent"]["ref"]).read_bytes()
                    before = (root / state_ref).read_bytes()
                    ws.write(INDEX, INDEX_HEAD)
                    observed = sha256((root / INDEX).read_bytes())
                    for phase, request, extra in (
                        ("activation-plan", {"scope_check": scope}, []),
                        ("activation-intent", req, []),
                        ("activation-publish", req, ["--publish-operation", "bind",
                                                     "--expected-state-sha256", original["sha256"]])):
                        with self.subTest(phase=phase):
                            request_ref = save(folder+"conflict-request.json", request)
                            proc = subprocess.run([sys.executable, str(REPO_ROOT / ".agents/scripts/knowledge_runtime.py"),
                                "--root", str(root), "--state", state_ref, "--phase", phase,
                                "--core-request", request_ref["ref"], *extra], capture_output=True, text=True, encoding="utf-8")
                            self.assertEqual(proc.returncode, 1, proc.stdout+proc.stderr)
                            refusal = json.loads(proc.stdout)
                            finding = refusal["findings"][0]
                            self.assertEqual(finding["code"], "registry_conflict")
                            self.assertEqual(finding["observed_registry_digest"], observed)
                            self.assertEqual(finding["policy_snapshot"], policy)
                            self.assertEqual(refusal["operation_outcome"]["action"], "successor_reapproval")
                            self.assertFalse(refusal["operation_outcome"]["retry_safe"])
                            self.assertTrue(refusal["operation_outcome"]["successor_requires_explicit_approval"])
                            self.assertFalse(refusal["transition_authorized"])
                            self.assertEqual((root / state_ref).read_bytes(), before)
                            self.assertEqual((root / policy["ref"]).read_bytes(), policy_raw)
                            self.assertEqual((root / req["intent"]["ref"]).read_bytes(), intent_raw)
                    continue
                result = publish_update(root, state_ref, original["sha256"], "bind", req)
                self.assertFalse(result["transition_authorized"])
                persisted = json.loads((root / state_ref).read_text(encoding="utf-8"))
                self.assertEqual(persisted["current_state"], "PLAN_REVIEW")
                # Count actual verified intent reads in this single context
                # invocation; ordinary scope/plan and pointer guards remain.
                import check_knowledge_targets as targets
                import knowledge_core as core
                actual_read = targets.evidence_json
                with patch.object(targets, "evidence_json", wraps=actual_read) as intent_reads, \
                        patch.object(core, "evidence_json", wraps=actual_read) as pointer_reads:
                    self.assertEqual(context(root, persisted)[1], intent["knowledge_intent"])
                    calls = [c for reader in (intent_reads, pointer_reads) for c in reader.call_args_list
                             if len(c.args)>=2 and c.args[1]==req["intent"]["ref"]]
                    self.assertEqual(len(calls), 1)
                # No reuse across invocations: changing even formatting of
                # immutable bytes must fail, with state and pin untouched.
                intent_path = root / req["intent"]["ref"]
                original_intent_bytes = intent_path.read_bytes()
                try:
                    intent_path.write_bytes(original_intent_bytes+b" ")
                    with self.assertRaises(CheckError):
                        context(root, persisted)
                finally:
                    intent_path.write_bytes(original_intent_bytes)
                # Real Git + actual ordinary result checker for all delivery names; the child return
                # is a fixture, never a claim of installed agent execution.
                # Real route into IMPLEMENTATION: approved entry, an actual PRE
                # tester cycle and the baseline_ready transition, so the whole
                # ordinary chain stays publisher-verified (strict v6 history).
                verification = "tests/test_refund.py"
                def publish_advance(advance_event, target, *, recovery_resolution=None, completion=None):
                    nonlocal persisted
                    source_state = persisted["current_state"]
                    edge = next(e for e in model(root, name)[1]
                                if (e[0], e[1], e[3]) == (source_state, advance_event, target))
                    decision = {"contract": "orchestrator-transition-decision/v1", "workflow_id": workflow,
                                "from_state": source_state, "event": advance_event, "to_state": target,
                                "guard": edge[2], "rationale": "fixture ordinary evaluation", "evidence": [checked],
                                "approval_ref": persisted["approval"]["knowledge_approval_ref"]}
                    if recovery_resolution is not None:
                        decision["recovery_resolution"] = recovery_resolution
                        decision["evidence"].append(recovery_resolution)
                    if target=="PLAN_REVIEW":
                        decision["plan_check"]=checked
                    before = save(state_ref, persisted)
                    publish_transition(root, state_ref, before["sha256"],
                        {"event": advance_event, "target": target,
                         "decision": save(folder + f"decision-{len(persisted['history'])+1}.json", decision),
                         **({"completion":completion} if completion is not None else {})})
                    persisted = json.loads((root / state_ref).read_text(encoding="utf-8"))
                    self.assertEqual(persisted["current_state"], target)
                def s_native(active, boundary, claim, action, action_path):
                    """Real parent session transcript with admitted/started/terminal records; the capture parser runs on it."""
                    from harness_evidence_fixture import NativeEvidenceFixture, MODEL
                    from capture_context_observation import capture as capture_observation, selected_gate
                    did = boundary["dispatch_id"]
                    session = ws.outside / (did + ".jsonl")
                    session.write_bytes(NativeEvidenceFixture.transcript(action=action, action_path=action_path)
                                        .replace(b".codex/AGENTS.md", selected_gate(root, MODEL).encode()))
                    session_sha = sha256(str(session.resolve()).encode())
                    admission = save(lifecycle_ref(workflow, active, "admitted"), {
                        "contract": "knowledge-core-native-admission/v1", "workflow_id": workflow, "boundary": active,
                        "claim": claim, "dispatch_id": did, "role": boundary["role"], "state": boundary["state"],
                        "owner": owner, "tool_call_id": did, "index": 0})
                    started = save(lifecycle_ref(workflow, active, "started"), {
                        "contract": "knowledge-core-native-start/v1", "admission": admission, "child_id": did,
                        "session_sha256": session_sha})
                    save(lifecycle_ref(workflow, active, "terminal"), {
                        "contract": "knowledge-core-native-terminal/v1", "admission": admission, "started": started,
                        "child_id": did, "session_sha256": session_sha, "status": "completed"})
                    observed = capture_observation(root, workflow, active, session)
                    self.assertEqual(observed["verdict"], "evidenced", observed)
                    return save(folder + did + "-context.json", observed)
                s_view = {}
                def s_slot(state_value, slot):
                    from knowledge_retry_policy import verified_state_view
                    return verified_state_view(root, state_value)["slots"].get(
                        slot, {"dispatches": 0, "executions": 0, "reserved": 0, "corrections": 0})
                def stage_tool(action, *args):
                    proc = subprocess.run([sys.executable, str(REPO_ROOT / ".agents/scripts/tester_stage.py"),
                        action, "--root", str(root), "--workflow-id", workflow, *args],
                        capture_output=True, text=True, encoding="utf-8")
                    self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
                    return json.loads(proc.stdout)
                def cancel_terminal(recovery_resolution):
                    # v6 historical audits require a complete ordinary chain to a
                    # real terminal; the explicit no-start/interrupted resolution
                    # drives the sanctioned BLOCKED -> CANCELLED cancellation.
                    nonlocal persisted
                    blocker_state = copy.deepcopy(persisted)
                    blocker_state["execution"]["blocker"] = {
                        "resume_target": persisted["current_state"], "reason": "fixture cancelled terminal"}
                    before = save(state_ref, persisted)
                    publish_transition(root, state_ref, before["sha256"],
                        {"candidate": save(folder+"terminal-blocker.json", blocker_state)}, update=True)
                    persisted = json.loads((root / state_ref).read_text(encoding="utf-8"))
                    blocked_event = next(e for e in model(root, name)[1]
                                         if e[0] == persisted["current_state"] and e[3] == "BLOCKED")[1]
                    publish_advance(blocked_event, "BLOCKED", recovery_resolution=recovery_resolution)
                    publish_advance("cancelled", "CANCELLED")
                publish_advance("approved", "PRE_IMPLEMENT_TESTING")
                pre_did="pre_implement_testing-1-1"
                def settle_pre(visit,*,success):
                    nonlocal persisted,pre_did
                    pre_prefix=folder+("pre-"+str(visit)+"-" if migrated_repair else "pre-")
                    opened = stage_tool("open", "--case-id", "VP-001", "--requirement-id", "REQ-001")
                    token = opened["cycle_token"]
                    persisted = json.loads((root / state_ref).read_text(encoding="utf-8"))
                    pre_did = f"pre_implement_testing-{visit}-1"
                    pre_dispatch = build_dispatch(workflow_id=workflow, dispatch_id=pre_did,
                        current_state="PRE_IMPLEMENT_TESTING", agent="tester", variant="tester.pre",
                        allowed_events=["baseline_ready", "pre_testing_blocked", "spec_or_scope_change_required"] if migrated_repair else ["baseline_ready", "pre_testing_blocked"],
                        mutation_boundary={"ownership": "test_only", "write_intent": "test_artifacts",
                                           "baseline_required": True})
                    pre_dispatch["agent_config"]["repository_root"] = str(root)
                    pre_dispatch_ref = save(pre_prefix+"dispatch.json", pre_dispatch)
                    pre_request = {"dispatch": pre_dispatch_ref, "allowed_paths": [verification]}
                    if multi_unit:
                        original_state = (root/state_ref).read_bytes()
                        with self.assertRaises(CheckError) as denied:
                            prepare(root,persisted,{**pre_request,"allowed_paths":[verification,reuse_path]})
                        self.assertEqual(denied.exception.code,"reuse_only_mutation_forbidden")
                        reused = root/reuse_path
                        original_reuse = reused.read_bytes()
                        try:
                            reused.write_bytes(original_reuse+b"# unauthorized drift\n")
                            with self.assertRaises(CheckError) as denied:
                                prepare(root,persisted,pre_request)
                            if migrated_repair and visit>1:
                                # First allocation under a migrated intent must
                                # preserve the predecessor workspace before the
                                # later global reuse-only delta guard can run.
                                self.assertEqual(denied.exception.code,"unit_staging_invalid")
                                self.assertIn("Logical migration preflight differs from retained predecessor debt and workspace",
                                              str(denied.exception))
                            else:
                                self.assertEqual(denied.exception.code,"reuse_only_mutation_forbidden",str(denied.exception))
                        finally:
                            reused.write_bytes(original_reuse)
                        self.assertEqual((root/state_ref).read_bytes(),original_state)
                    pre_proposal = prepare(root, persisted, pre_request)
                    pre_request["baseline"] = save(pre_prefix+"dispatch-baseline.json", pre_proposal["baseline"])
                    pre_request["preflight"] = save(pre_prefix+"dispatch-preflight.json", pre_proposal["preflight"])
                    pre_boundary = dict(pre_proposal["boundary"],
                        baseline=pre_request["baseline"], preflight=pre_request["preflight"])
                    pre_request["boundary"] = save(pre_prefix+"dispatch-boundary.json", pre_boundary)
                    pre_armed = publish_update(root, state_ref, save(state_ref, persisted)["sha256"], "arm", pre_request)
                    pre_claim = save(pre_prefix+"claim.json", {"contract": CLAIM, "workflow_id": workflow,
                        "boundary": pre_request["boundary"], "dispatch_id": pre_did,
                        "intent_digest": req["intent"]["sha256"]})
                    publish_update(root, state_ref, pre_armed["state_sha256"], "claim",
                        {"boundary": pre_request["boundary"], "claim": pre_claim})
                    persisted = json.loads((root / state_ref).read_text(encoding="utf-8"))
                    pre_observation = (s_native(pre_request["boundary"], pre_boundary, pre_claim, "write", verification)
                                       if s_profile else None)
                    pre_manifest = save(pre_prefix+"manifest.json", {"workflow_id": workflow,
                        "verification_plan_ref": persisted["artifacts"]["verification_plan"],
                        "source_snapshot_ref": folder+"pre-baseline.json",
                        "entries": [{"artifact_id": "A1", "requirement_or_case_ids": ["REQ-001", "VP-001"]}]})
                    # Tester close reads the canonical writable alias. The
                    # committed delivery retains immutable evidence per cycle.
                    pre_report_ref = folder+"pre-test-report.md"
                    ws.write(pre_report_ref, "\x60\x60\x60yaml\npre_test_report:\n  status: "+("ready" if success else "failed")+"\n  cycle_token: "+token+
                        "\n  pre_test_execution_plan_ref: "+folder+"pre-plan.json\n  manifest_ref: "+pre_manifest["ref"]+
                        "\n  source_snapshot_ref: "+folder+"pre-baseline.json\n  observations:\n"+
                        "    - artifact_id: A1\n      requirement_or_case_ids: [REQ-001, VP-001]\n      observation: passed\n"+
                        "  blockers: "+("[]\n" if success else "\n    - classification: verification_plan_gap\n      detail: fixture requires explicit scope reapproval\n")+"\x60\x60\x60\n")
                    ws.write(verification, ("fixture verification visit "+str(visit)+"\n"
                                           if migrated_repair else "fixture disabled-policy verification\n"))
                    pre_payload = build_result(root, workflow_id=workflow, dispatch_id=pre_did, agent="tester",
                        executor_agent="tester", current_state="PRE_IMPLEMENT_TESTING", variant="tester.pre",
                        proposed_event="baseline_ready" if success else "spec_or_scope_change_required", changed_paths=[verification])
                    pre_payload["context_preflight"]["role_instruction"] = ".agents/agent_instructions/tester.md"
                    pre_payload["result"] = {"pre_test_report": {"status": "ready" if success else "failed", "cycle_token": token,
                        "report_ref": pre_report_ref, "manifest_ref": pre_manifest["ref"]}}
                    pre_ret = save(pre_prefix+"return.json", pre_payload)
                    pre_ordinary = save(pre_prefix+"ordinary.json", build_evidence(dispatch_id=pre_did,
                        baseline_ref=pre_request["baseline"]["ref"], actual_changed_paths=[verification],
                        gate_paths_read=[GATE]))
                    pre_code, pre_report, _ = build_report(argparse.Namespace(
                        dispatch=pre_dispatch_ref["ref"], result=pre_ret["ref"], boundary_evidence=pre_ordinary["ref"],
                        context_observation=pre_observation["ref"] if pre_observation else None), root)
                    self.assertEqual(pre_code, 0, pre_report)
                    pre_acceptance = save(pre_prefix+"acceptance.json", pre_report)
                    if not s_profile:  # S core results are indexed only by the protected `index-result` publication
                        persisted["metadata"]["raw_context"]["agent_outputs"].append({
                            "result_contract": "result-contract/v1", "dispatch_id": pre_did, "agent": "tester",
                            "variant": "tester.pre", "result_ref": pre_ret["ref"],
                            "acceptance_ref": pre_acceptance["ref"]})
                    persisted["artifacts"]["pre_test_report"] = pre_report_ref
                    persisted["artifacts"]["base_spec_test_manifest"] = pre_manifest["ref"]
                    before = save(state_ref, persisted)
                    publish_transition(root, state_ref, before["sha256"],
                        {"candidate": save(pre_prefix+"ordinary-update.json", persisted)}, update=True)
                    stage_tool("close")
                    persisted = json.loads((root / state_ref).read_text(encoding="utf-8"))
                    pre_resolution_request = {"return": pre_ret, "ordinary_evidence": pre_ordinary,
                                              "acceptance": pre_acceptance}
                    if s_profile:
                        pre_resolution_request["context_observation"] = pre_observation
                        indexed = publish_update(root, state_ref, save(state_ref, persisted)["sha256"], "index-result",
                                                 pre_resolution_request)
                        self.assertEqual(indexed["outcome"], "result_indexed")
                        persisted = json.loads((root / state_ref).read_text(encoding="utf-8"))
                    pre_resolved = resolve(root, persisted, pre_resolution_request)
                    pre_resolution_request["receipt"] = save(pre_prefix+"receipt.json", pre_resolved["receipt"])
                    pre_resolution = dict(pre_resolved["resolution"])
                    pre_resolution["receipt"] = pre_resolution_request["receipt"]
                    pre_resolution_request["resolution"] = save(pre_prefix+"resolution.json", pre_resolution)
                    before = save(state_ref, persisted)
                    pre_committed = publish_update(root, state_ref, before["sha256"], "commit", pre_resolution_request)
                    self.assertIs(pre_committed["ordinary_success"],success)
                    persisted = json.loads((root / state_ref).read_text(encoding="utf-8"))
                    return pre_resolution_request["receipt"]

                if migrated_repair:
                    predecessor=settle_pre(1,success=False)
                    publish_advance("spec_or_scope_change_required",planning)
                    old_intent=req["intent"]
                    old_checked=checked
                    ws.write(plan,plan_text.replace("change_ids: [CHG-001]","change_ids: [CHG-099]"))
                    revised_scope=save(folder+"migration-scope.json",make_scope_check(root,workflow,plan,policy["sha256"],
                        approval["approved_scope"]+approval["approved_verification_scope"],
                        persisted["artifacts"],[plan],staging_ref))
                    semantic=plan_check(root,persisted,{"scope_check":revised_scope})
                    self.assertEqual(semantic["outcome"],"passed",semantic)
                    proof=semantic["unit_revision"]
                    self.assertEqual(proof["previous_intent"],old_intent)
                    self.assertEqual(proof["previous_plan_check"],old_checked)
                    self.assertEqual(proof["previous_result"],predecessor)
                    self.assertTrue(proof["logical_debt_migration"]["pending"])
                    checked=save(folder+"migration-plan-check.json",semantic)
                    publish_advance(edge[1],"PLAN_REVIEW")
                    revised_req={"plan_check":checked,"baseline":baseline}
                    prior_approval=copy.deepcopy(persisted)
                    prior_approval["approval"].update(approval,required=True)
                    before=(root/state_ref).read_bytes()
                    with self.assertRaisesRegex(CheckError,"new explicit approval"):
                        bind_checked(root,prior_approval,revised_req)
                    self.assertEqual((root/state_ref).read_bytes(),before)
                    approved_state=copy.deepcopy(persisted)
                    approved_state["approval"].update(approval,required=True,
                        knowledge_approval_ref="fixture-logical-migration-approval")
                    publish_transition(root,state_ref,sha256(before),{"candidate":save(
                        folder+"migration-approval.json",approved_state)},update=True)
                    persisted=json.loads((root/state_ref).read_bytes())
                    intent=bind_checked(root,persisted,revised_req)
                    self.assertEqual(intent["outcome"],"passed",intent)
                    req={**revised_req,"intent":save(folder+"migration-intent.json",intent["knowledge_intent"])}
                    publish_update(root,state_ref,sha256((root/state_ref).read_bytes()),"bind",req)
                    persisted=json.loads((root/state_ref).read_bytes())
                    publish_advance("approved","PRE_IMPLEMENT_TESTING")
                    migrated=settle_pre(2,success=True)
                    value=json.loads((root/migrated["ref"]).read_bytes())
                    self.assertEqual(value["unit_debt"]["migration_digest"],canonical_digest(proof))
                    self.assertEqual(value["unit_debt"]["pending_before"],proof["logical_debt_migration"]["pending"])
                else:
                    settle_pre(1,success=True)
                publish_advance("baseline_ready", "IMPLEMENTATION")
                self.assertEqual(persisted["active_agent"], "implementer")
                event = "fix_ready" if name == "wf_bug_resolving" else "implementation_ready"
                if multi_unit:
                    def unit_request(uid, did, paths):
                        envelope = build_dispatch(workflow_id=workflow, dispatch_id=did,
                                                   allowed_events=[event,"compile_failed","blocked"])
                        envelope["agent_config"]["repository_root"]=str(root)
                        if uid is not None:
                            envelope["execution_unit_id"]=uid
                        return {"dispatch":save(folder+did+"-dispatch.json",envelope),
                                "allowed_paths":paths}
                    second_scope=[second_source]+private_paths+([source] if shared_handover else [])+knowledge_paths
                    def finalize_unit(uid,did,path,*,success=True,mutate=True):
                        nonlocal persisted
                        scope=second_scope if uid=="TASK-002" else [path]
                        r=unit_request(uid,did,scope)
                        q=prepare(root,persisted,r)
                        if s_profile:
                            from knowledge_retry_policy import verified_state_view
                            slot=q["boundary"]["slot_id"]
                            spent=s_slot(persisted,slot)
                            recovery_before=verified_state_view(root,persisted)["workflow_recovery"]
                            # A crash before arm leaves no reservation, and an identical re-prepare is the same boundary.
                            self.assertEqual(spent["reserved"],0)
                            self.assertEqual(prepare(root,persisted,r)["boundary"],q["boundary"])
                        r["baseline"]=save(folder+did+"-baseline.json",q["baseline"])
                        r["preflight"]=save(folder+did+"-preflight.json",q["preflight"])
                        r["boundary"]=save(folder+did+"-boundary.json",
                            {**q["boundary"],"baseline":r["baseline"],"preflight":r["preflight"]})
                        before=save(state_ref,persisted)
                        if s_profile:
                            # Substituted slot, attempt or unit identities refuse at arm without any allocation.
                            state_bytes=(root/state_ref).read_bytes()
                            for field,value in (("slot_id","forged-slot"),("attempt",q["boundary"]["attempt"]+1),
                                                ("execution_unit_id","TASK-002" if uid=="TASK-001" else "TASK-001")):
                                forged=save(folder+did+"-forged-"+field+".json",{**q["boundary"],field:value,
                                    "baseline":r["baseline"],"preflight":r["preflight"]})
                                with self.subTest(forged=field), self.assertRaises(CheckError) as refused:
                                    publish_update(root,state_ref,before["sha256"],"arm",{**r,"boundary":forged})
                                self.assertEqual(refused.exception.code,"core_boundary_invalid")
                                self.assertEqual(str(refused.exception),
                                                 "Boundary pointer differs from prepared dispatch; differing keys: "+field)
                                self.assertEqual((root/state_ref).read_bytes(),state_bytes)
                            # A live parent or delegated-writer lifecycle excludes this unit at prepare and at arm, separately.
                            for marker in ("core-parent-live.json","core-delegated-writer-live.json"):
                                held_lock=root/(folder+marker)
                                held_lock.write_bytes(b"{}")
                                try:
                                    with self.subTest(held=marker):
                                        with self.assertRaisesRegex(CheckError,"still live or unresolved"):
                                            prepare(root,persisted,r)
                                        with self.assertRaisesRegex(CheckError,"still live or unresolved"):
                                            publish_update(root,state_ref,before["sha256"],"arm",r)
                                        self.assertEqual((root/state_ref).read_bytes(),state_bytes)
                                finally:
                                    held_lock.unlink()
                        if staged_repair and did=="unit-first-repair":
                            alterations={"writer_receipt":{"ref":folder+"forged.json","sha256":"0"*64}}
                            if migrated_repair:
                                alterations["migration_digest"]="0"*64
                            state_bytes=(root/state_ref).read_bytes()
                            for field,value in alterations.items():
                                forged=copy.deepcopy(q["boundary"])
                                forged["unit_post_repair"][field]=value
                                forged.update(baseline=r["baseline"],preflight=r["preflight"])
                                bad={**r,"boundary":save(folder+"forged-repair-"+field+"-boundary.json",forged)}
                                with self.subTest(forged_repair=field), self.assertRaises(CheckError) as refused:
                                    publish_update(root,state_ref,before["sha256"],"arm",bad)
                                self.assertEqual(refused.exception.code,"core_boundary_invalid")
                                self.assertEqual(str(refused.exception),
                                                 "Boundary pointer differs from prepared dispatch; differing keys: unit_post_repair")
                                self.assertEqual((root/state_ref).read_bytes(),state_bytes)
                        if s_profile and staged_repair and did=="unit-first-repair":
                            # VP-003: a debt fault between prepare and arm, and again after arm before claim, is the exact
                            # post_writer_knowledge_debt refusal; the first allocates nothing, the second keeps its reservation.
                            saved_doc=(root/doc).read_bytes()
                            state_bytes=(root/state_ref).read_bytes()
                            try:
                                (root/doc).unlink()
                                with self.assertRaises(CheckError) as faulted:
                                    publish_update(root,state_ref,before["sha256"],"arm",r)
                                self.post_writer_assessment_of(faulted.exception,uid,doc)
                                self.assertEqual((root/state_ref).read_bytes(),state_bytes)
                            finally:
                                (root/doc).write_bytes(saved_doc)
                        if independent_units and uid=="TASK-001":
                            from runtime_state_publication import StateConflictError
                            # Both independent proposals are eligible against the
                            # same idle state. Exactly one may arm its boundary.
                            other=unit_request("TASK-002","independent-racing-unit",second_scope)
                            other_q=prepare(root,persisted,other)
                            self.assertEqual(other_q["boundary"]["unit_dependency_receipts"],{})
                            self.assertNotEqual(other_q["boundary"]["slot_id"],q["boundary"]["slot_id"])
                            for key in ("baseline","preflight"):
                                other[key]=save(folder+"independent-race-"+key+".json",other_q[key])
                            other["boundary"]=save(folder+"independent-race-boundary.json",
                                {**other_q["boundary"],"baseline":other["baseline"],"preflight":other["preflight"]})
                        if s_profile and shared_handover and did=="unit-second":
                            # VP-004 / CR-004,007: the failed attempt's private path is restored to its verified-absent state, which
                            # a sparse baseline omits. Production prepare and arm refuse with the exact pin and overwrite nothing.
                            state_bytes=(root/state_ref).read_bytes()
                            failed_bytes=(root/second_source).read_bytes()
                            (root/second_source).unlink()
                            try:
                                for surface,call in (
                                        ("prepare",lambda: prepare(root,persisted,unit_request("TASK-002","unit-second-restored",second_scope))),
                                        ("arm",lambda: publish_update(root,state_ref,before["sha256"],"arm",r))):
                                    with self.subTest(restored_private_path=surface), self.assertRaises(CheckError) as stale:
                                        call()
                                    self.assertEqual(stale.exception.code,"unit_edit_stale_bytes")
                                    self.assertIn(second_source,str(stale.exception))
                                    self.assertEqual((root/state_ref).read_bytes(),state_bytes)
                                    self.assertFalse((root/second_source).exists())
                            finally:
                                (root/second_source).write_bytes(failed_bytes)
                            # CR-006: a tracked private file edited by the failed attempt, then restored independently to its
                            # exact HEAD bytes (clean in Git), is refused with the same pin at production prepare and arm.
                            head_bytes=subprocess.run(["git","show","HEAD:"+tracked_private],cwd=root,check=True,
                                                      capture_output=True).stdout
                            failed_tracked=(root/tracked_private).read_bytes()
                            self.assertNotEqual(failed_tracked,head_bytes)
                            (root/tracked_private).write_bytes(head_bytes)
                            try:
                                self.assertEqual(subprocess.run(["git","status","--porcelain","--",tracked_private],cwd=root,
                                                                check=True,capture_output=True,text=True).stdout,"")
                                for surface,call in (
                                        ("prepare",lambda: prepare(root,persisted,unit_request("TASK-002","unit-second-tracked",second_scope))),
                                        ("arm",lambda: publish_update(root,state_ref,before["sha256"],"arm",r))):
                                    with self.subTest(restored_tracked_path=surface), self.assertRaises(CheckError) as stale:
                                        call()
                                    self.assertEqual(stale.exception.code,"unit_edit_stale_bytes")
                                    self.assertIn(tracked_private,str(stale.exception))
                                    self.assertEqual((root/state_ref).read_bytes(),state_bytes)
                                    self.assertEqual((root/tracked_private).read_bytes(),head_bytes)
                            finally:
                                (root/tracked_private).write_bytes(failed_tracked)
                        armed=publish_update(root,state_ref,before["sha256"],"arm",r)
                        if s_profile:
                            armed_bytes=(root/state_ref).read_bytes()
                            held=s_slot(json.loads(armed_bytes),slot)
                            # After the arm CAS the uncertain execution is reserved and counted as dispatched, not executed.
                            self.assertEqual((held["dispatches"],held["executions"],held["reserved"]),
                                             (spent["dispatches"]+1,spent["executions"],1))
                            # A committed duplicate arm is inert: it refuses and changes neither state nor charge.
                            with self.assertRaises(CheckError):
                                publish_update(root,state_ref,armed["state_sha256"],"arm",r)
                            self.assertEqual((root/state_ref).read_bytes(),armed_bytes)
                            self.assertEqual(s_slot(json.loads(armed_bytes),slot),held)
                        if s_profile and (did=="unit-first-repair" if staged_repair else did=="unit-first"):
                            self.s3b_armed_recovery(root,state_ref,uid,doc=doc if staged_repair else None)
                        if independent_units and uid=="TASK-001":
                            armed_bytes=(root/state_ref).read_bytes()
                            armed_state=json.loads(armed_bytes)
                            with self.assertRaises(StateConflictError):
                                publish_update(root,state_ref,before["sha256"],"arm",other)
                            with self.assertRaisesRegex(CheckError,"Cannot arm another unresolved boundary"):
                                publish_update(root,state_ref,armed["state_sha256"],"arm",other)
                            with self.assertRaisesRegex(CheckError,"Outstanding boundary or dispatch claim"):
                                prepare(root,armed_state,other)
                            self.assertEqual((root/state_ref).read_bytes(),armed_bytes)
                            self.assertEqual(armed_state["execution"]["project_knowledge"]["outstanding_boundary"],r["boundary"])
                            wrong_claim=save(folder+"independent-race-claim.json",{"contract":CLAIM,
                                "workflow_id":workflow,"boundary":other["boundary"],
                                "dispatch_id":"independent-racing-unit","intent_digest":req["intent"]["sha256"]})
                            with self.assertRaisesRegex(CheckError,"Dispatch claim differs from armed role/state/intent"):
                                publish_update(root,state_ref,armed["state_sha256"],"claim",
                                               {"boundary":other["boundary"],"claim":wrong_claim})
                            self.assertEqual((root/state_ref).read_bytes(),armed_bytes)
                        claim=save(folder+did+"-claim.json",{"contract":CLAIM,"workflow_id":workflow,
                            "boundary":r["boundary"],"dispatch_id":did,"intent_digest":req["intent"]["sha256"]})
                        if s_profile and staged_repair and did=="unit-first-repair":
                            armed_bytes=(root/state_ref).read_bytes()
                            held_before=s_slot(json.loads(armed_bytes),slot)
                            saved_doc=(root/doc).read_bytes()
                            try:
                                (root/doc).unlink()
                                with self.assertRaises(CheckError) as faulted:
                                    publish_update(root,state_ref,armed["state_sha256"],"claim",
                                                   {"boundary":r["boundary"],"claim":claim})
                                self.post_writer_assessment_of(faulted.exception,uid,doc)
                                # The refusal keeps the existing reservation and spawns nothing.
                                self.assertEqual((root/state_ref).read_bytes(),armed_bytes)
                                self.assertEqual(s_slot(json.loads(armed_bytes),slot),held_before)
                            finally:
                                (root/doc).write_bytes(saved_doc)
                        if s_profile and shared_handover and did=="unit-second":
                            # VP-004 / CR-007: the same restoration after arm is refused at the production claim, before any spawn.
                            armed_bytes=(root/state_ref).read_bytes()
                            held_bytes=(root/second_source).read_bytes()
                            (root/second_source).unlink()
                            try:
                                with self.assertRaises(CheckError) as stale:
                                    publish_update(root,state_ref,armed["state_sha256"],"claim",
                                                   {"boundary":r["boundary"],"claim":claim})
                                self.assertEqual(stale.exception.code,"unit_edit_stale_bytes")
                                self.assertIn(second_source,str(stale.exception))
                                self.assertEqual((root/state_ref).read_bytes(),armed_bytes)
                                self.assertFalse((root/second_source).exists())
                            finally:
                                (root/second_source).write_bytes(held_bytes)
                            # CR-006: the tracked private file restored to its exact HEAD bytes is refused at the production claim.
                            head_bytes=subprocess.run(["git","show","HEAD:"+tracked_private],cwd=root,check=True,
                                                      capture_output=True).stdout
                            held_tracked=(root/tracked_private).read_bytes()
                            (root/tracked_private).write_bytes(head_bytes)
                            try:
                                with self.assertRaises(CheckError) as stale:
                                    publish_update(root,state_ref,armed["state_sha256"],"claim",
                                                   {"boundary":r["boundary"],"claim":claim})
                                self.assertEqual(stale.exception.code,"unit_edit_stale_bytes")
                                self.assertIn(tracked_private,str(stale.exception))
                                self.assertEqual((root/state_ref).read_bytes(),armed_bytes)
                                self.assertEqual((root/tracked_private).read_bytes(),head_bytes)
                            finally:
                                (root/tracked_private).write_bytes(held_tracked)
                        claimed=publish_update(root,state_ref,armed["state_sha256"],"claim",
                                               {"boundary":r["boundary"],"claim":claim})
                        persisted=json.loads((root/state_ref).read_text(encoding="utf-8"))
                        if s_profile:
                            s_native(r["boundary"],q["boundary"],claim,"write",scope[0])
                        if independent_units and uid=="TASK-001":
                            claimed_bytes=(root/state_ref).read_bytes()
                            with self.assertRaisesRegex(CheckError,"Exactly one unclaimed armed boundary required"):
                                publish_update(root,state_ref,claimed["state_sha256"],"claim",
                                               {"boundary":r["boundary"],"claim":claim})
                            self.assertEqual((root/state_ref).read_bytes(),claimed_bytes)
                        with self.assertRaises(CheckError):
                            prepare(root,persisted,unit_request("TASK-002","parallel-forbidden",[second_source]))
                        changed=list(scope) if mutate else []
                        if staged_repair and not success:
                            # Failed original writer may mutate production but
                            # must leave actual pending capture for its retry.
                            changed=[path for path in changed if path not in knowledge_paths]
                        for item in changed:
                            if staged_repair and item==INDEX:
                                ws.write(INDEX,INDEX_HEAD+f"| {REFUND} | {doc} | {sources} |\n")
                            elif staged_repair and item==doc:
                                ws.write(doc,f"# Refund fixture\n\nChange {workflow}. [history](../../../.agents/plans/b07/)\n")
                            else:
                                ws.write(item,"fixture unit "+uid+" "+did+"\n")
                        payload=build_result(root,workflow_id=workflow,dispatch_id=did,
                                             changed_paths=changed,proposed_event=event if success else "compile_failed")
                        payload["result"]["compile_validation"]["result"]="passed" if success else "failed"
                        payload["result"]["impact_handoff"]["changed_files"]=changed
                        ret=save(folder+did+"-return.json",payload)
                        ordinary=save(folder+did+"-ordinary.json",build_evidence(
                            dispatch_id=did,baseline_ref=r["baseline"]["ref"],actual_changed_paths=changed,
                            gate_paths_read=[GATE]))
                        child_spend=0
                        if s_unit_child and did=="unit-second":
                            # The original return is malformed (a defect only a charged correction can fix).
                            malformed=copy.deepcopy(payload)
                            malformed.pop("executor_agent")
                            original=save(ret["ref"],malformed)
                            child_spend=self.s3b_unit_child_scenario(root,boundary=q["boundary"],slot_a=first["slot_id"],
                                ret=original,ordinary=ordinary,corrected=canonical_bytes(payload))
                            persisted=json.loads((root/state_ref).read_text(encoding="utf-8"))
                        if s_profile and staged_repair and did=="unit-first-repair":
                            self.s3b_early_settlement_fault(root,state_ref,
                                {"boundary":r["boundary"],"return":ret,"ordinary_evidence":ordinary},doc,uid)
                        final=publish_update(root,state_ref,sha256((root/state_ref).read_bytes()),"finalize-return",
                                             {"boundary":r["boundary"],"return":ret,"ordinary_evidence":ordinary})
                        self.assertIs(final["ordinary_success"],success)
                        self.assertFalse(final["transition_authorized"])
                        persisted=json.loads((root/state_ref).read_text(encoding="utf-8"))
                        if s_profile:
                            from knowledge_execution_units import unit_editors
                            settled=s_slot(persisted,slot)
                            # The unit's own settlement is charged exactly once; its correction children live in the correction fold
                            # of the same slot and are never debited a second time into the ordinary slot view.
                            self.assertEqual((settled["dispatches"],settled["executions"],settled["reserved"],
                                              settled["corrections"]),
                                             (held["dispatches"],spent["executions"]+1,0,spent["corrections"]))
                            self.assertEqual(verified_state_view(root,persisted)["correction"]["slot_spend"].get(slot,{}).get("corrections",0),
                                             child_spend)
                            # An untargeted retry of a failed unit is one task retry and one workflow recovery; a first attempt is free.
                            retry=q["boundary"]["retry_reservation"]["category"]=="task_retry"
                            settled_view=verified_state_view(root,persisted)
                            self.assertEqual(settled_view["workflow_recovery"],recovery_before+int(retry))
                            # The correction fold's workflow total is those recoveries plus exactly the charged children.
                            self.assertEqual(settled_view["correction"]["workflow_spend"],settled_view["workflow_recovery"]+child_spend)
                            committed=(root/state_ref).read_bytes()
                            # Resending the committed settlement is inert: same state bytes, same charge, no second result.
                            publish_update(root,state_ref,sha256(committed),"finalize-return",
                                           {"boundary":r["boundary"],"return":ret,"ordinary_evidence":ordinary})
                            self.assertEqual((root/state_ref).read_bytes(),committed)
                            self.assertEqual(s_slot(persisted,slot),settled)
                            s_view["editors"]=unit_editors(root,persisted,semantic,
                                __import__("knowledge_core").closed(root,workflow,persisted["execution"]["project_knowledge"]),
                                q["boundary"]["intent_digest"])
                        return q["boundary"]
                    invalid_requests=[(None,"implicit-bypass",[source]),
                                      ("TASK-999","unknown-unit",[source]),
                                      ("TASK-001","outside-unit",[source,second_source])]
                    if not independent_units:
                        invalid_requests.append(("TASK-002","unmet-dependency",second_scope))
                    for uid,did,scope in invalid_requests:
                        with self.subTest(uid=uid,did=did), self.assertRaises(CheckError):
                            prepare(root,persisted,unit_request(uid,did,scope))
                    if s_unit_child:
                        # One real independent root, recorded before any unit dispatch; its spend must survive the unit change.
                        root_fx=SLifecycle(self,root=root)
                        root_fx.publish("record-correction-decision",
                                        {"decision":root_fx.classify_independent("root-genesis","FORMAT-R")})
                        persisted=json.loads((root/state_ref).read_text(encoding="utf-8"))
                    first=finalize_unit("TASK-001","unit-first",source)
                    self.assertEqual(first["attempt"],1)
                    with self.assertRaises(CheckError):
                        publish_advance(event,"TESTING")
                    with self.assertRaises(CheckError):
                        prepare(root,persisted,unit_request("TASK-001","unit-first-again",[source]))
                    if not independent_units:
                        original_bytes=(root/source).read_bytes()
                        try:
                            ws.write(source,"invalidated accepted dependency\n")
                            with self.assertRaises(CheckError):
                                prepare(root,persisted,unit_request("TASK-002","stale-dependency",second_scope))
                        finally:
                            (root/source).write_bytes(original_bytes)
                    if shared_handover:
                        failed=finalize_unit("TASK-002","unit-second-failed",second_source,success=False)
                        self.assertEqual(failed["attempt"],1)
                        with self.assertRaises(CheckError):
                            publish_advance(event,"TESTING")
                        with self.assertRaises(CheckError):
                            prepare(root,persisted,unit_request("TASK-001","retake-shared",[source]))
                    second=finalize_unit("TASK-002","unit-second",second_source)
                    self.assertEqual(second["attempt"],2 if shared_handover else 1)
                    if shared_handover:
                        self.assertEqual(second["slot_id"],failed["slot_id"])
                        original_shared=(root/source).read_bytes()
                        try:
                            ws.write(source,"unauthorized change after handover\n")
                            with self.assertRaises(CheckError):
                                publish_advance(event,"TESTING")
                        finally:
                            (root/source).write_bytes(original_shared)
                    self.assertNotEqual(first["slot_id"],second["slot_id"])
                    self.assertEqual(set(second["unit_dependency_receipts"]),set() if independent_units else {"TASK-001"})
                    if s_profile:
                        from knowledge_execution_units import aggregate
                        from knowledge_retry_policy import verified_state_view
                        digest=first["intent_digest"]
                        records=__import__("knowledge_core").closed(root,workflow,persisted["execution"]["project_knowledge"])
                        coverage=s_view["editors"]["coverage"]
                        # Every actual edit in order, including the failed reconciled attempt of a successor.
                        # The staged writer unit also edits the knowledge documents it alone owns.
                        writer_docs={path:("TASK-002","TASK-002") for path in knowledge_paths}
                        self.assertEqual(coverage,{**({source:["TASK-001","TASK-002","TASK-002"],second_source:["TASK-002","TASK-002"],
                                                      **{path:["TASK-002","TASK-002"] for path in private_paths}}
                                         if shared_handover else {source:["TASK-001"],second_source:["TASK-002"]}),
                                         **{path:["TASK-002"] for path in knowledge_paths}})
                        self.assertEqual({p:(v["original_unit"],v["latest_edit_unit"]) for p,v in s_view["editors"]["paths"].items()},
                                         {source:("TASK-001","TASK-002" if shared_handover else "TASK-001"),
                                          second_source:("TASK-002","TASK-002"),
                                          **{path:("TASK-002","TASK-002") for path in private_paths},**writer_docs})
                        # An independent process reopens the retained state with the production readers.
                        self.assertEqual(SLifecycle(self,root=root).fresh_verify(),{"ok":True})
                        if s_unit_child:
                            # Retained-history readers replay the settled children, both grants and the corrected return.
                            self.assertEqual(SLifecycle(self,root=root).fresh_verify(historical=True),{"ok":True})
                        proof=aggregate(root,persisted,semantic,records,digest)
                        self.assertEqual(proof["unit_editors"],s_view["editors"])
                        self.assertEqual(aggregate(root,persisted,semantic,records,digest,historical=True)["unit_editors"],
                                         s_view["editors"])
                        # Settling B never charged A's slot; only the unit's own retry spent a workflow recovery.
                        a_slot=s_slot(persisted,first["slot_id"])
                        self.assertEqual((a_slot["dispatches"],a_slot["executions"],a_slot["corrections"],a_slot["task_retries"]),(1,1,0,0))
                        self.assertEqual(verified_state_view(root,persisted)["workflow_recovery"],1 if shared_handover else 0)
                        self.assertEqual(verified_state_view(root,persisted)["correction"]["workflow_spend"],
                                         verified_state_view(root,persisted)["workflow_recovery"]+(3 if s_unit_child else 0))
                        # Exit freshness: any verified-edited path that changed afterwards refuses the exit before it overwrites.
                        edited=(root/source).read_bytes()
                        try:
                            ws.write(source,"unattributed change after the verified edits\n")
                            with self.assertRaises(CheckError) as stale:
                                publish_advance(event,"TESTING")
                            # The receipt freshness gate refuses first; the aggregate's own unit_edit_stale_bytes check
                            # (reachable only with receipts that still match) is asserted in test_knowledge_core.
                            self.assertIn(stale.exception.code,("execution_unit_projection_invalid","unit_edit_stale_bytes"))
                            self.assertRegex(str(stale.exception),"stale|no longer matches")
                            self.assertEqual((root/source).read_bytes(),b"unattributed change after the verified edits\n")
                        finally:
                            (root/source).write_bytes(edited)
                    publish_advance(event,"TESTING")
                    if post_repair:
                        def settle_tester(did, *, success, advance=True, interrupt=False):
                            nonlocal persisted
                            opened=stage_tool("open","--case-id","VP-001","--requirement-id","REQ-001",
                                "--testing-source-state",persisted["testing"]["source_state"],
                                "--report",persisted["artifacts"]["implementation_report"])
                            persisted=json.loads((root/state_ref).read_bytes())
                            token=opened["cycle_token"]
                            verdict="passed" if success else "failed"
                            test_event="tests_passed" if success else "production_failure"
                            envelope=build_dispatch(workflow_id=workflow,dispatch_id=did,
                                current_state="TESTING",agent="tester",variant="tester.verify",
                                allowed_events=["tests_passed","production_failure","testing_blocked"],
                                mutation_boundary={"ownership":"test_only","write_intent":"test_artifacts",
                                                   "baseline_required":True})
                            envelope["agent_config"]["repository_root"]=str(root)
                            dispatch_ref=save(folder+did+"-dispatch.json",envelope)
                            request={"dispatch":dispatch_ref,"allowed_paths":[verification]}
                            q=prepare(root,persisted,request)
                            if s_profile:
                                tslot=q["boundary"]["slot_id"]
                                t_spent=s_slot(persisted,tslot)
                                # Before the arm nothing is reserved; an identical re-prepare after a crash gives the same boundary.
                                self.assertEqual(t_spent["reserved"],0)
                                self.assertEqual(prepare(root,persisted,request)["boundary"],q["boundary"])
                            for key in ("baseline","preflight"):
                                request[key]=save(folder+did+"-"+key+".json",q[key])
                            request["boundary"]=save(folder+did+"-boundary.json",
                                {**q["boundary"],"baseline":request["baseline"],"preflight":request["preflight"]})
                            armed=publish_update(root,state_ref,save(state_ref,persisted)["sha256"],"arm",request)
                            if s_profile:
                                armed_bytes=(root/state_ref).read_bytes()
                                t_held=s_slot(json.loads(armed_bytes),tslot)
                                self.assertEqual((t_held["dispatches"],t_held["executions"],t_held["reserved"]),
                                                 (t_spent["dispatches"]+1,t_spent["executions"],1))
                                with self.assertRaises(CheckError):  # a committed duplicate arm is inert
                                    publish_update(root,state_ref,armed["state_sha256"],"arm",request)
                                self.assertEqual((root/state_ref).read_bytes(),armed_bytes)
                                if interrupt:
                                    # The retry is interrupted right after its reservation: everything below is read back from disk.
                                    on_disk=json.loads((root/state_ref).read_bytes())
                                    self.assertEqual(SLifecycle(self,root=root).fresh_verify(),{"ok":True})
                                    self.assertEqual(s_slot(on_disk,tslot),t_held)       # uncertain work stays reserved
                                    reopened_status=recovery_status(root,on_disk)
                                    assessed=reopened_status["stop_recovery_assessment"]
                                    self.assertEqual((reopened_status["status"],reopened_status["finalization"] if "finalization" in reopened_status else None),
                                                     ("unclaimed",None))
                                    self.assertEqual((assessed["route"],assessed["claim"],assessed["observed_delta_paths"]),
                                                     ("verify_explicit_no_start_and_unchanged_baseline",None,[]))
                                    self.assertFalse(any(assessed[k_] for k_ in ("retry_safe","transition_authorized",
                                                                                  "release_authorized","successor_authorized")))
                                    competing=copy.deepcopy(envelope)
                                    competing["dispatch_id"]=did+"-competing"
                                    with self.assertRaisesRegex(CheckError,"Outstanding boundary or dispatch claim"):   # never redispatched
                                        prepare(root,on_disk,{"dispatch":save(folder+did+"-competing-dispatch.json",competing),
                                                              "allowed_paths":[verification]})
                                    self.assertEqual((root/state_ref).read_bytes(),armed_bytes)
                                    self.assertEqual(s_slot(on_disk,tslot),t_held)
                            claim=save(folder+did+"-claim.json",{"contract":CLAIM,"workflow_id":workflow,
                                "boundary":request["boundary"],"dispatch_id":did,"intent_digest":req["intent"]["sha256"]})
                            publish_update(root,state_ref,armed["state_sha256"],"claim",
                                {"boundary":request["boundary"],"claim":claim})
                            persisted=json.loads((root/state_ref).read_bytes())
                            if s_profile:
                                s_native(request["boundary"],q["boundary"],claim,"write",verification)
                            # Canonical tester delivery retains the failed report
                            # before the later cycle can reuse its writable alias.
                            report=save(folder+"test-report.json",{
                                "status":verdict,"cycle_token":token,
                                "verification_plan_ref":persisted["artifacts"]["verification_plan"],
                                "test_execution_plan_ref":persisted["artifacts"]["test_execution_plan"],
                                "source_change_ref":persisted["artifacts"]["implementation_report"],
                                "testing_source_state":persisted["testing"]["source_state"],
                                "case_results":[{"case_id":"VP-001","result":verdict,"evidence_mode":"executed",
                                    "evidence_refs":[persisted["artifacts"]["implementation_report"]]}],
                                "conclusion":{"result":verdict,"blocking_failures":[] if success else ["fixture production failure"]},
                                "failures":[] if success else [{"case_id":"VP-001","classification":"production_code",
                                                                "probable_cause":"fixture production failure"}]})
                            payload=build_result(root,workflow_id=workflow,dispatch_id=did,
                                agent="tester",executor_agent="tester",current_state="TESTING",
                                variant="tester.verify",proposed_event=test_event,changed_paths=[])
                            payload["context_preflight"]["role_instruction"]=".agents/agent_instructions/tester.md"
                            payload["result"]={"test_report":{"status":verdict,"cycle_token":token,"report_ref":report["ref"]}}
                            ret=save(folder+did+"-return.json",payload)
                            ordinary=save(folder+did+"-ordinary.json",build_evidence(dispatch_id=did,
                                baseline_ref=request["baseline"]["ref"],actual_changed_paths=[],gate_paths_read=[GATE]))
                            candidate=copy.deepcopy(persisted)
                            candidate["artifacts"]["test_report"]=report["ref"]
                            publish_transition(root,state_ref,sha256((root/state_ref).read_bytes()),
                                {"candidate":save(folder+did+"-artifact-update.json",candidate)},update=True)
                            stage_tool("close")
                            request_final={"boundary":request["boundary"],"return":ret,"ordinary_evidence":ordinary}
                            if s_profile and interrupt:
                                from knowledge_finalization import read_prepared, prepared_status
                                preimage=(root/state_ref).read_bytes()
                                expected=sha256(preimage)
                                with patch("knowledge_activation.replace_locked",side_effect=OSError("pre-CAS tester retry fault")):
                                    with self.assertRaises(OSError):
                                        publish_update(root,state_ref,expected,"finalize-return",request_final)
                                # The retry stopped at its prepared finalization journal: reopen from disk.
                                self.assertEqual((root/state_ref).read_bytes(),preimage)
                                on_disk=json.loads(preimage)
                                journal_ref,prepared=read_prepared(root,workflow,request["boundary"])
                                journal_bytes=(root/journal_ref["ref"]).read_bytes()
                                self.assertEqual((prepared["source_state_sha256"],prepared["request"]),(expected,request_final))
                                self.assertEqual(prepared_status(root,on_disk,request["boundary"])["status"],"prepared")
                                self.assertEqual(s_slot(on_disk,tslot),t_held)           # still reserved, not executed or released
                                self.assertEqual(SLifecycle(self,root=root).fresh_verify(),{"ok":True})
                                journal_status=recovery_status(root,on_disk)
                                assessed=journal_status["stop_recovery_assessment"]
                                self.assertEqual((journal_status["status"],journal_status["finalization"]["action"]),
                                                 ("completed","revalidate_exact_finalization"))
                                self.assertEqual(assessed["route"],"replay_exact_finalization_or_retain")
                                self.assertIsNotNone(assessed["claim"])
                                self.assertFalse(any(assessed[k_] for k_ in ("retry_safe","transition_authorized",
                                                                              "release_authorized","successor_authorized")))
                                competing=copy.deepcopy(envelope)
                                competing["dispatch_id"]=did+"-competing"
                                with self.assertRaisesRegex(CheckError,"Outstanding boundary or dispatch claim"):   # journal recovery never redispatches
                                    prepare(root,on_disk,{"dispatch":save(folder+did+"-competing-dispatch.json",competing),
                                                          "allowed_paths":[verification]})
                                self.assertEqual((root/state_ref).read_bytes(),preimage)
                                self.assertEqual(s_slot(on_disk,tslot),t_held)
                            final=publish_update(root,state_ref,sha256((root/state_ref).read_bytes()),"finalize-return",request_final)
                            self.assertIs(final["ordinary_success"],success)
                            persisted=json.loads((root/state_ref).read_bytes())
                            if s_profile:
                                t_settled=s_slot(persisted,tslot)
                                self.assertEqual((t_settled["dispatches"],t_settled["executions"],t_settled["reserved"]),
                                                 (t_held["dispatches"],t_spent["executions"]+1,0))
                            if s_profile and interrupt:
                                committed=(root/state_ref).read_bytes()
                                self.assertEqual((root/journal_ref["ref"]).read_bytes(),journal_bytes)   # the same journal committed
                                # A committed duplicate is inert: no publication, same bytes, same charge.
                                with patch("knowledge_activation.replace_locked",side_effect=AssertionError("replay must not publish")):
                                    publish_update(root,state_ref,sha256(committed),"finalize-return",request_final)
                                self.assertEqual((root/state_ref).read_bytes(),committed)
                                self.assertEqual(s_slot(json.loads(committed),tslot),t_settled)
                                # A conflicting digest for the SAME return path refuses and changes nothing. The route is
                                # recorded exactly: publication refuses first (observed code below), so the committed-input
                                # conflict branch is asserted separately against the real committed journal.
                                from knowledge_finalization import committed_status
                                conflicting={"ref":ret["ref"],"sha256":"0"*64}
                                self.assertNotEqual(conflicting,ret)
                                self.assertEqual(conflicting["ref"],ret["ref"])
                                request_conflict={**request_final,"return":conflicting}
                                with self.assertRaises(CheckError) as refused:
                                    publish_update(root,state_ref,sha256(committed),"finalize-return",request_conflict)
                                self.assertEqual(refused.exception.code,"core_finalization_conflict")
                                self.assertEqual((root/state_ref).read_bytes(),committed)
                                committed_state=json.loads(committed)
                                self.assertEqual(committed_status(root,committed_state,request=request_final)["status"],"committed")
                                with self.assertRaises(CheckError) as conflict:
                                    committed_status(root,committed_state,request=request_conflict)
                                self.assertEqual(conflict.exception.code,"core_finalization_conflict")
                                self.assertIn("differs from original input",str(conflict.exception))
                                self.assertEqual((root/state_ref).read_bytes(),committed)
                                self.assertEqual(s_slot(json.loads(committed),tslot),t_settled)
                                self.assertEqual((root/journal_ref["ref"]).read_bytes(),journal_bytes)
                            if advance:
                                publish_advance(test_event,"CODE_REVIEW" if success else "IMPLEMENTATION")
                            return q["boundary"]

                        failed_tester=settle_tester("w04-post-failure",success=False,advance=not s_tester_retry)
                        if s_tester_retry:
                            # Qualified same-entry retry: the failed tester, after the accepted logical writer, runs again on its
                            # original slot as an ordinary retry; it carries no production-repair authority.
                            retry_tester=settle_tester("w04-post-failure-retry",success=False,interrupt=s_profile)
                            self.assertEqual(retry_tester["slot_id"],failed_tester["slot_id"])
                            self.assertEqual((failed_tester["attempt"],retry_tester["attempt"]),(1,2))
                            self.assertNotIn("unit_post_repair",retry_tester)
                            self.assertNotEqual(retry_tester["retry_reservation"]["category"],"correction")
                        if staged_repair:
                            # A real new POST entry cannot reopen capture debt.
                            saved_doc=(root/doc).read_bytes()
                            state_bytes=(root/state_ref).read_bytes()
                            try:
                                (root/doc).unlink()
                                with self.assertRaises(CheckError) as reopened:
                                    prepare(root,persisted,unit_request("TASK-001","reopen-debt",[source]))
                                if s_profile:
                                    # OBS-1 / VP-003: the rejected request itself carries the pre-allocation stop-and-ask
                                    # assessment (unit, rollback plus the pending target with capability/path, safe options).
                                    # A standalone recovery query has no outstanding boundary and infers no unrecorded unit.
                                    self.post_writer_assessment_of(reopened.exception,"TASK-001",doc)
                                    obs1=recovery_status(root,persisted)
                                    self.assertEqual((obs1["status"],obs1.get("boundary")),("no_outstanding_boundary",None))
                                    self.assertNotIn("stop_recovery_assessment",obs1)
                                    self.assertNotIn("post_writer_knowledge_debt",obs1)
                                self.assertEqual((root/state_ref).read_bytes(),state_bytes)
                            finally:
                                (root/doc).write_bytes(saved_doc)
                        if s_profile and shared_handover:
                            # VP-006: B edited the shared path last, so after the real POST failure A holds no repair or undo
                            # authority over it; the refusal happens at prepare, before anything is overwritten or charged.
                            from knowledge_execution_units import unit_editors
                            state_bytes=(root/state_ref).read_bytes()
                            source_bytes=(root/source).read_bytes()
                            with self.assertRaises(CheckError) as stale:
                                prepare(root,persisted,unit_request("TASK-001","stale-owner-repair",[source]))
                            self.assertEqual(stale.exception.code,"unit_edit_stale_owner")
                            self.assertIn("latest verified editor is TASK-002",str(stale.exception))
                            self.assertEqual((root/state_ref).read_bytes(),state_bytes)
                            self.assertEqual((root/source).read_bytes(),source_bytes)
                            history=unit_editors(root,persisted,semantic,
                                __import__("knowledge_core").closed(root,workflow,persisted["execution"]["project_knowledge"]),
                                first["intent_digest"])["paths"][source]
                            self.assertEqual([e["unit_id"] for e in history["edits"]],["TASK-001","TASK-002","TASK-002"])
                            self.assertEqual((history["original_unit"],history["latest_edit_unit"]),("TASK-001","TASK-002"))
                            # VP-006 / CR-009,010: the opted-in final owner B settles a real unstaged POST repair. Its edit is the
                            # only repair edit (A, B failed, B retry, POST-repair B), carries A's completion through the real retained
                            # transition, and the committed settlement and the historical reopen show the same history.
                            repaired=finalize_unit("TASK-002","unit-second-repair",second_source)
                            self.assertNotIn("unit_post_repair",repaired)
                            self.assertEqual(set(repaired["unit_dependency_receipts"]),{"TASK-001"})
                            self.assertEqual(repaired["unit_dependency_receipts"],second["unit_dependency_receipts"])
                            digest=first["intent_digest"]
                            records=__import__("knowledge_core").closed(root,workflow,persisted["execution"]["project_knowledge"])
                            view=unit_editors(root,persisted,semantic,records,digest)
                            self.assertEqual([(e["unit_id"],e["dispatch_id"],e["repair"]) for e in view["paths"][source]["edits"]],
                                             [("TASK-001","unit-first",False),("TASK-002","unit-second-failed",False),
                                              ("TASK-002","unit-second",False),("TASK-002","unit-second-repair",True)])
                            self.assertEqual([e["repair"] for e in view["paths"][second_source]["edits"]],[False,False,True])
                            self.assertEqual((view["paths"][source]["original_unit"],view["paths"][source]["latest_edit_unit"]),
                                             ("TASK-001","TASK-002"))
                            self.assertEqual(view,s_view["editors"])
                            self.assertEqual(unit_editors(root,persisted,semantic,records,digest,historical=True),view)
                            self.assertEqual(SLifecycle(self,root=root).fresh_verify(),{"ok":True})
                            self.assertEqual(SLifecycle(self,root=root).fresh_verify(historical=True),{"ok":True})
                            continue
                        prior_second_bytes=(root/second_source).read_bytes()
                        repaired=finalize_unit("TASK-001","unit-first-repair",source)
                        if staged_repair:
                            self.assertEqual(repaired["unit_post_repair"]["contract"],"knowledge-unit-post-repair/v1")
                            self.assertEqual(repaired["staging_slot"],"repair:unit:TASK-001")
                            from knowledge_staging_schedule import deferral_allowed
                            self.assertFalse(deferral_allowed(intent["knowledge_intent"]["staging_schedule"],repaired))
                            if migrated_repair:
                                self.assertEqual(repaired["unit_post_repair"]["migration_digest"],
                                                 canonical_digest(semantic["unit_revision"]))
                        self.assertEqual(repaired["attempt"],1)
                        self.assertEqual(repaired["intent_digest"],first["intent_digest"])
                        self.assertNotEqual(repaired["slot_id"],first["slot_id"])
                        with self.assertRaises(CheckError):
                            publish_advance(event,"TESTING")
                        refreshed=finalize_unit("TASK-002","unit-second-repair",second_source,
                                               mutate=post_repair=="mutate")
                        self.assertEqual(refreshed["attempt"],1)
                        self.assertNotEqual(refreshed["slot_id"],second["slot_id"])
                        self.assertNotEqual(refreshed["unit_dependency_receipts"],second["unit_dependency_receipts"])
                        k=persisted["execution"]["project_knowledge"]
                        final_receipt=json.loads((root/k["results"][-1]["evidence"]["ref"]).read_bytes())
                        completion=final_receipt["execution_unit_completion"]
                        if staged_repair:
                            self.assertEqual(refreshed["unit_post_repair"],repaired["unit_post_repair"])
                            self.assertEqual(final_receipt["unit_debt"]["disposition"],"reconciled")
                            self.assertEqual(final_receipt["unit_debt"]["pending_before"],[])
                            self.assertEqual(final_receipt["unit_debt"]["pending_after"],[])
                            self.assertEqual(completion["revalidation"]["post_repair"],repaired["unit_post_repair"])
                        if shared_handover:
                            transfer=final_receipt["unit_handover"]
                            self.assertEqual(transfer["before"],transfer["after"])
                            self.assertEqual(completion["revalidation"]["shared_predecessor_snapshot"],transfer["before"])
                            from knowledge_core import closed
                            from knowledge_result_lineage import committed_payload
                            from knowledge_execution_units import verify_completion
                            records=closed(root,workflow,k)
                            b,e=records[-1]
                            actual_payload,issues=committed_payload(root,workflow,b,e)
                            self.assertEqual(issues,[])
                            forged=copy.deepcopy(final_receipt)
                            forged["execution_unit_completion"]["revalidation"]["shared_predecessor_snapshot"]={}
                            with self.assertRaisesRegex(CheckError,"Dependency revalidation differs"):
                                verify_completion(root,b,forged,actual_payload,[],historical=True,
                                    state=persisted,plan=semantic,records=records[:-1])
                        if post_repair=="revalidate":
                            self.assertEqual(completion["actual_paths"],[])
                            self.assertEqual((root/second_source).read_bytes(),prior_second_bytes)
                            self.assertEqual(completion["revalidation"]["contract"],"knowledge-unit-dependency-revalidation/v1")
                        else:
                            self.assertEqual(completion["actual_paths"],[second_source])
                            self.assertNotIn("revalidation",completion)
                        publish_advance(event,"TESTING")
                        settle_tester("w04-post-success",success=True)

                        did="w04-post-review"
                        envelope=build_dispatch(workflow_id=workflow,dispatch_id=did,current_state="CODE_REVIEW",
                            agent="code_reviewer",variant="reviewer.review",allowed_events=["review_accepted","blocked"],
                            mutation_boundary={"ownership":"review_reports","write_intent":"none","baseline_required":False})
                        envelope["agent_config"]["repository_root"]=str(root)
                        request={"dispatch":save(folder+did+"-dispatch.json",envelope)}
                        q=prepare(root,persisted,request,review=True)
                        request["readiness"]=save(folder+did+"-readiness.json",q["readiness"])
                        request["boundary"]=save(folder+did+"-boundary.json",
                            {**q["boundary"],"readiness":request["readiness"]})
                        armed=publish_update(root,state_ref,sha256((root/state_ref).read_bytes()),"review-arm",request)
                        claim=save(folder+did+"-claim.json",{"contract":CLAIM,"workflow_id":workflow,
                            "boundary":request["boundary"],"dispatch_id":did,"intent_digest":req["intent"]["sha256"]})
                        publish_update(root,state_ref,armed["state_sha256"],"claim",
                            {"boundary":request["boundary"],"claim":claim})
                        persisted=json.loads((root/state_ref).read_bytes())
                        if s_profile:
                            s_native(request["boundary"],q["boundary"],claim,"read",source)
                        payload=build_result(root,workflow_id=workflow,dispatch_id=did,
                            agent="code_reviewer",executor_agent="code_reviewer",variant="reviewer.review",
                            current_state="CODE_REVIEW",proposed_event="review_accepted",changed_paths=[])
                        payload["context_preflight"]["role_instruction"]=".agents/agent_instructions/code_reviewer.md"
                        payload["result"]={"review_summary":{"assessment":"no blocking findings"},
                            "review_findings":[],"documentation_comment_findings":[]}
                        report=save(folder+did+"-report.json",payload["result"])
                        ret=save(folder+did+"-return.json",payload)
                        ordinary=save(folder+did+"-ordinary.json",build_evidence(dispatch_id=did,
                            method="tool_history",baseline_ref=None,mutation_observed=False,actual_changed_paths=[],
                            gate_paths_read=[GATE]))
                        candidate=copy.deepcopy(persisted)
                        candidate["artifacts"]["review_report"]=report["ref"]
                        publish_transition(root,state_ref,sha256((root/state_ref).read_bytes()),
                            {"candidate":save(folder+did+"-artifact-update.json",candidate)},update=True)
                        final=publish_update(root,state_ref,sha256((root/state_ref).read_bytes()),"finalize-return",
                            {"boundary":request["boundary"],"return":ret,"ordinary_evidence":ordinary,"review_report":report})
                        persisted=json.loads((root/state_ref).read_bytes())
                        publish_advance("review_accepted","COMPLETED",completion=save(folder+"completion.json",complete(root,persisted)))
                        self.assertEqual(persisted["status"],"completed")
                        count=(9 if shared_handover else 8)+int(migrated_repair)+int(s_tester_retry)
                        self.assertEqual(historical(root,persisted)["resolution_count"],count)
                        if migrated_repair:
                            original=root/semantic["unit_revision"]["previous_result"]["ref"]
                            original_bytes=original.read_bytes()
                            try:
                                original.write_bytes(original_bytes+b" ")
                                with self.assertRaises(CheckError):
                                    historical(root,persisted)
                            finally:
                                original.write_bytes(original_bytes)
                            self.assertEqual(historical(root,persisted)["resolution_count"],count)
                        if staged_repair:
                            proof=refreshed["unit_post_repair"]
                            target=root/proof["failure_transition"]["ref"]
                            raw=target.read_bytes()
                            try:
                                target.write_bytes(raw+b" ")
                                with self.assertRaises(CheckError):
                                    historical(root,persisted)
                            finally:
                                target.write_bytes(raw)
                        if s_profile:
                            # VP-005: an otherwise valid retained S history whose derived logical slot disagrees is refused
                            # as an S allocation mismatch (not B3), with no state change.
                            before_state=(root/state_ref).read_bytes()
                            with patch("knowledge_core.logical_slot",return_value="mismatched-logical-slot"):
                                with self.assertRaises(CheckError) as mismatch:
                                    historical(root,persisted)
                            self.assertEqual(mismatch.exception.code,"core_recovery_invalid")
                            self.assertIn("Historical S allocation differs from derived logical slot",str(mismatch.exception))
                            self.assertNotIn("B3",str(mismatch.exception))
                            self.assertEqual((root/state_ref).read_bytes(),before_state)
                        remove_git_dir(root/".git")
                        self.assertEqual(historical(root,persisted)["resolution_count"],count)
                        continue
                    test_did="w04-terminal-test"
                    test_dispatch=build_dispatch(workflow_id=workflow,dispatch_id=test_did,
                        current_state="TESTING",agent="tester",variant="tester.verify",
                        allowed_events=["tests_passed","testing_blocked"],
                        mutation_boundary={"ownership":"test_only","write_intent":"test_artifacts",
                                           "baseline_required":True})
                    test_dispatch["agent_config"]["repository_root"]=str(root)
                    test_request={"dispatch":save(folder+"w04-test-dispatch.json",test_dispatch),
                                  "allowed_paths":[verification]}
                    stage_tool("open","--case-id","VP-001","--requirement-id","REQ-001",
                               "--testing-source-state",persisted["testing"]["source_state"],
                               "--report",persisted["artifacts"]["implementation_report"])
                    persisted=json.loads((root/state_ref).read_text(encoding="utf-8"))
                    q=prepare(root,persisted,test_request)
                    test_request["baseline"]=save(folder+"w04-test-baseline.json",q["baseline"])
                    test_request["preflight"]=save(folder+"w04-test-preflight.json",q["preflight"])
                    test_request["boundary"]=save(folder+"w04-test-boundary.json",
                        {**q["boundary"],"baseline":test_request["baseline"],"preflight":test_request["preflight"]})
                    publish_update(root,state_ref,save(state_ref,persisted)["sha256"],"arm",test_request)
                    persisted=json.loads((root/state_ref).read_text(encoding="utf-8"))
                    diag=save(folder+"w04-no-start.json",{"contract":"knowledge-core-no-start/v1",
                        "workflow_id":workflow,"boundary":test_request["boundary"],"dispatch_id":test_did,
                        "outcome":"not_started","source":"cooperating-dispatch-owner","reason":"fixture terminal"})
                    resolution=save(folder+"w04-cancel-resolution.json",
                                    no_start(root,persisted,{"diagnostic":diag})["resolution"])
                    publish_update(root,state_ref,save(state_ref,persisted)["sha256"],"no-start",
                                   {"diagnostic":diag,"resolution":resolution})
                    persisted=json.loads((root/state_ref).read_text(encoding="utf-8"))
                    cancel_terminal(resolution)
                    self.assertEqual(historical(root,persisted)["resolution_count"],5 if shared_handover else 4)
                    if s_unit_child=="with_git":
                        continue    # the retained replay without a Git checkout is its own test
                    remove_git_dir(root/".git")
                    self.assertEqual(historical(root,persisted)["resolution_count"],5 if shared_handover else 4)
                    if s_unit_child=="without_git":
                        # VP-002 integrity: with no checkout, the retained grants and confirmations verify, and changed
                        # referenced bytes under the unchanged pointer fail evidence_unusable in separate runs.
                        self.assertEqual(SLifecycle(self,root=root).fresh_verify(historical=True),{"ok":True})
                        for name in ("grant-g-b-1.json","grant-confirmation-g-b-1.json",
                                     "grant-g-b-2.json","grant-confirmation-g-b-2.json"):
                            target=root/folder/name
                            original_bytes=target.read_bytes()
                            try:
                                target.write_bytes(original_bytes+b" ")
                                with self.subTest(altered=name):
                                    verdict=SLifecycle(self,root=root).fresh_verify(historical=True)
                                    self.assertEqual((verdict["ok"],verdict.get("code")),(False,"evidence_unusable"))
                            finally:
                                target.write_bytes(original_bytes)
                        self.assertEqual(SLifecycle(self,root=root).fresh_verify(historical=True),{"ok":True})
                    continue
                dispatch = build_dispatch(workflow_id=workflow,
                                          allowed_events=[event, "compile_failed", "blocked"])
                dispatch["agent_config"]["repository_root"] = str(root)
                dispatch_ref = save(folder+"dispatch.json", dispatch)
                request = {"dispatch": dispatch_ref, "allowed_paths": [source]}
                original = save(state_ref, persisted)
                # Bound disabled core operations must not consult optional live
                # policy, registry or context resolver. Fail the actual readers
                # if invoked; all mandatory context and scope checks still run.
                with patch("check_knowledge_targets.resolve_knowledge_policy",
                           side_effect=AssertionError("unexpected live policy read")) as live_policy, \
                        patch("check_knowledge_targets.current_registry",
                              side_effect=AssertionError("unexpected disabled registry read")) as registry, \
                        patch("resolve_knowledge_context.select",
                              side_effect=AssertionError("unexpected optional resolver")) as selector:
                    prepared = prepare(root, persisted, request)
                    self.assertIsNone(prepared["preflight"]["policy_drift"])
                    live_policy.assert_not_called()
                    registry.assert_not_called()
                    selector.assert_not_called()
                self.assertEqual(prepared["boundary"]["attempt"], 1)
                request["baseline"] = save(folder+"dispatch-baseline.json", prepared["baseline"])
                # Exercise old bool telemetry with unchanged immutable pin:
                # new arm and claim compare all enforcement fields.
                legacy_preflight = {**prepared["preflight"], "policy_drift": True}
                request["preflight"] = save(folder+"preflight.json", legacy_preflight)
                boundary = {**prepared["boundary"], "baseline": request["baseline"], "preflight": request["preflight"]}
                request["boundary"] = save(folder+"boundary.json", boundary)
                if recovery and not veto:
                    # Simulate a process dying after acquiring the lease but
                    # before arm CAS; no claim or child authority exists.
                    with state_lock(root/state_ref,original["sha256"],operation="arm",boundary=request["boundary"]):
                        with self.assertRaises(FileExistsError):
                            retained_lock(root,persisted,{})
                    script=("import os,sys,json; from pathlib import Path; "
                            "sys.path.insert(0,sys.argv[1]); "
                            "from runtime_state_publication import state_lock; "
                                                        "root=Path(sys.argv[2]); target=root/sys.argv[3]; boundary=json.loads(sys.argv[5]); "
                            "lock=state_lock(target,sys.argv[4],operation='arm',boundary=boundary); "
                            "lock.__enter__(); os._exit(0)")
                    proc=subprocess.run([sys.executable,"-c",script,str(REPO_ROOT/".agents/scripts"),str(root),
                                         state_ref,original["sha256"],json.dumps(request["boundary"]),workflow],
                                        capture_output=True,text=True)
                    self.assertEqual(proc.returncode,0,proc.stdout+proc.stderr)
                    lock_diag=save(folder+"orphan-lock.json",retained_lock(root,persisted,{})["diagnostic"])
                    with self.assertRaises(FileExistsError):
                        publish_update(root,state_ref,original["sha256"],"arm",request)
                    self.assertTrue(list((root/folder).glob("core-publication-rejected-*.json")))
                    recovered_lock=publish_update(root,state_ref,original["sha256"],"recover-lock",{"diagnostic":lock_diag})
                    self.assertEqual(recovered_lock["outcome"],"publication_lock_recovered")
                    # The historical preflight has bool drift telemetry; only
                    # that field can differ from today's unobserved telemetry.
                    state_bytes=(root/state_ref).read_bytes()
                    saved_boundary=(root/request["boundary"]["ref"]).read_bytes()
                    self.assertEqual(orphan_arm(root,persisted,{"diagnostic":lock_diag})["boundary"],request["boundary"])
                    for slot,key,value in (
                        ("preflight","policy_drift","unknown"),
                        ("preflight","outcome","blocked"),
                        ("baseline","policy_drift",None),
                    ):
                        changed=copy.deepcopy(prepared)
                        changed[slot][key]=value
                        with self.subTest(orphan_evidence=slot,field=key), \
                                patch("knowledge_recovery_control.prepare",return_value=changed):
                            with self.assertRaisesRegex(CheckError,"Unpublished arm baseline/readiness changed"):
                                orphan_arm(root,persisted,{"diagnostic":lock_diag})
                            self.assertEqual((root/state_ref).read_bytes(),state_bytes)
                            self.assertEqual((root/request["boundary"]["ref"]).read_bytes(),saved_boundary)
                    recovered_arm=publish_update(root,state_ref,original["sha256"],"recover-orphan-arm",{"diagnostic":lock_diag})
                    self.assertEqual(recovered_arm["outcome"],"unpublished_arm_lease_recovered")
                armed = publish_update(root, state_ref, original["sha256"], "arm", request)
                claim = save(folder+"claim.json", {"contract": CLAIM, "workflow_id": workflow,
                             "boundary": request["boundary"], "dispatch_id": dispatch["dispatch_id"],
                             "intent_digest": req["intent"]["sha256"]})
                claim_req = save(folder+"claim-request.json", {"boundary": request["boundary"], "claim": claim})
                proc = subprocess.run([sys.executable, str(REPO_ROOT / ".agents/scripts/knowledge_runtime.py"),
                    "--root", str(root), "--state", state_ref, "--phase", "activation-publish",
                    "--publish-operation", "claim", "--expected-state-sha256", armed["state_sha256"],
                    "--core-request", claim_req["ref"]], capture_output=True, text=True, encoding="utf-8")
                self.assertEqual(proc.returncode, 0, proc.stdout+proc.stderr)
                claimed = json.loads(proc.stdout)
                self.assertEqual(claimed["outcome"], "claimed")
                self.assertFalse(claimed["transition_authorized"])
                if recovery:
                    active=request["boundary"]
                    persisted=json.loads((root/state_ref).read_text(encoding="utf-8"))
                    owner="a"*64
                    save(".agents/orchestration/runtime/.knowledge-core-session-binding.json",
                         {"contract":"knowledge-core-session-binding/v1","workflow_id":workflow,
                          "state_ref":state_ref,"workspace":str(root.resolve()),"session_sha256":owner})
                    self.assertEqual(current_binding(root,workflow)["session_sha256"],owner)
                    # W01b.2: actual CLI publisher fixture, observed claimed native
                    # uncertainty; a recovery classification never grants release.
                    unknown_status=recovery_status(root,persisted)
                    self.assertEqual(unknown_status["status"],"unknown")
                    self.assertEqual(unknown_status["stop_recovery_assessment"]["route"],
                                     "retain_fence_until_verified_cessation")
                    self.assertFalse(unknown_status["stop_recovery_assessment"]["release_authorized"])
                    self.assertFalse(unknown_status["stop_recovery_assessment"]["successor_authorized"])
                    if veto:
                        with self.assertRaisesRegex(CheckError,"exact native pre-start veto"):
                            no_start(root,persisted,{})
                        save(lifecycle_ref(workflow,active,"vetoed"),
                             {"contract":"knowledge-core-native-veto/v1","workflow_id":workflow,
                              "boundary":active,"claim":claim,"dispatch_id":dispatch["dispatch_id"],
                              "role":"implementer","state":"IMPLEMENTATION","owner":owner,
                              "tool_call_id":"call","index":0,"reason":"verified pre-start veto"})
                        veto_status=recovery_status(root,persisted)
                        self.assertEqual(veto_status["stop_recovery_assessment"]["route"],
                                         "reconcile_exact_native_veto")
                        self.assertFalse(veto_status["stop_recovery_assessment"]["transition_authorized"])
                        diag=save(folder+"veto-diagnostic.json",no_start(root,persisted,{})["diagnostic"])
                        resolution=save(folder+"veto-resolution.json",no_start(root,persisted,{"diagnostic":diag})["resolution"])
                        before=save(state_ref,persisted)
                        result=publish_update(root,state_ref,before["sha256"],"no-start",{"diagnostic":diag,"resolution":resolution})
                        self.assertFalse(result["ordinary_success"])
                        persisted=json.loads((root/state_ref).read_text(encoding="utf-8"))
                        # Only the real PRE baseline result is recorded; the vetoed
                        # implementer dispatch itself must leave no result.
                        self.assertEqual([e["dispatch_id"] for e in
                            persisted["execution"]["project_knowledge"]["results"]], [pre_did])
                        retry=copy.deepcopy(dispatch);retry["dispatch_id"]="impl-retry"
                        retry_ref=save(folder+"retry-dispatch.json",retry)
                        self.assertEqual(prepare(root,persisted,{"dispatch":retry_ref,"allowed_paths":[source]})["boundary"]["attempt"],2)
                        cancel_terminal(resolution)
                        remove_git_dir(root/".git")
                        self.assertEqual(historical(root,persisted)["resolution_count"],2)
                        continue
                    with self.assertRaisesRegex(CheckError,"native terminal lifecycle"):
                        for_resolution(root,workflow,active,boundary,claim)
                    admission=save(lifecycle_ref(workflow,active,"admitted"),
                        {"contract":"knowledge-core-native-admission/v1","workflow_id":workflow,
                         "boundary":active,"claim":claim,"dispatch_id":dispatch["dispatch_id"],
                         "role":"implementer","state":"IMPLEMENTATION","owner":owner,"tool_call_id":"call","index":0})
                    admitted_status=recovery_status(root,persisted)
                    self.assertEqual(admitted_status["status"],"admitted")
                    self.assertEqual(admitted_status["stop_recovery_assessment"]["route"],
                                     "retain_fence_until_verified_cessation")
                    self.assertFalse(admitted_status["stop_recovery_assessment"]["release_authorized"])
                    start=save(lifecycle_ref(workflow,active,"started"),
                        {"contract":"knowledge-core-native-start/v1","admission":admission,
                         "child_id":"actual-child","session_sha256":"b"*64})
                    started_status=recovery_status(root,persisted)
                    self.assertEqual(started_status["status"],"started")
                    self.assertEqual(started_status["stop_recovery_assessment"]["route"],
                                     "retain_fence_until_verified_cessation")
                    self.assertFalse(started_status["stop_recovery_assessment"]["retry_safe"])
                    with self.assertRaisesRegex(CheckError,"observed native terminal"):
                        interrupted(root,persisted,{})
                    terminal=save(lifecycle_ref(workflow,active,"terminal"),
                        {"contract":"knowledge-core-native-terminal/v1","admission":admission,"started":start,
                         "child_id":"actual-child","session_sha256":"b"*64,"status":"aborted"})
                    parent=save(folder+"core-parent-live.json",{"contract":"knowledge-core-parent/v1",
                         "workflow_id":workflow,"owner":owner,"state":"IMPLEMENTATION","role":"implementer",
                         "entry":"fixture","claim":claim,"boundary":active,"id":"actual-child",
                         "session_sha256":"b"*64,"call_id":"call"})
                    with self.assertRaisesRegex(CheckError,"lifecycle still live"):
                        interrupted(root,persisted,{})
                    writer_ref=folder+"core-delegated-writer-live.json"
                    writer_value={"contract":"knowledge-core-delegated-writer/v1","workflow_id":workflow,
                                  "parent_id":"actual-child","child_id":"actual-child.worker",
                                  "parent_tool_call_id":"nested-call","claim":claim,"allowed_paths":[source]}
                    writer=save(writer_ref,writer_value)
                    with self.assertRaises((CheckError,OSError)):
                        retained_writer(root,persisted,{})
                    save(folder+"core-writer-terminal-"+writer["sha256"]+".json",
                         {"contract":"knowledge-core-writer-terminal/v1","workflow_id":workflow,
                          "marker":writer,"reservation":writer_value,"status":"aborted"})
                    writer_diag=save(folder+"writer-recovery.json",retained_writer(root,persisted,{})["diagnostic"])
                    before=save(state_ref,persisted)
                    writer_recovered=publish_update(root,state_ref,before["sha256"],"recover-writer",{"diagnostic":writer_diag})
                    self.assertEqual(writer_recovered["outcome"],"writer_marker_recovered")
                    self.assertFalse((root/writer_ref).exists())
                    recovery_diag=save(folder+"parent-recovery.json",retained_parent(root,persisted,{})["diagnostic"])
                    before=save(state_ref,persisted)
                    recovered=publish_update(root,state_ref,before["sha256"],"recover-parent",{"diagnostic":recovery_diag})
                    self.assertEqual(recovered["outcome"],"parent_marker_recovered")
                    self.assertFalse((root/parent["ref"]).exists())
                    ws.write(source,"unreconciled partial mutation\n")
                    retained_status=recovery_status(root,persisted)
                    self.assertEqual(retained_status["unreconciled_paths"],[source])
                    self.assertEqual(retained_status["stop_recovery_assessment"]["route"],
                                     "reconcile_terminal_return_or_interrupted_delta")
                    self.assertEqual(retained_status["stop_recovery_assessment"]["observed_delta_paths"],[source])
                    self.assertFalse(retained_status["stop_recovery_assessment"]["release_authorized"])
                    with self.assertRaisesRegex(CheckError,"unresolved workspace delta"):
                        interrupted(root,persisted,{})
                    partial=save(folder+"partial-mutation.json",partial_mutation(root,persisted,{})["diagnostic"])
                    result=publish_update(root,state_ref,before["sha256"],"record-partial",{"diagnostic":partial})
                    self.assertEqual(result["outcome"],"partial_mutation_recorded")
                    persisted=json.loads((root/state_ref).read_text(encoding="utf-8"))
                    before=save(state_ref,persisted)
                    self.assertEqual(persisted["execution"]["project_knowledge"]["partial_recovery"],partial)
                    partial_status=recovery_status(root,persisted)
                    self.assertEqual(partial_status["stop_recovery_assessment"]["route"],
                                     "reconcile_recorded_partial_mutation")
                    self.assertFalse(partial_status["stop_recovery_assessment"]["successor_authorized"])
                    (root/source).unlink()
                    diag=save(folder+"interrupted.json",interrupted(root,persisted,{})["diagnostic"])
                    resolution=save(folder+"interrupted-resolution.json",interrupted(root,persisted,{"diagnostic":diag})["resolution"])
                    result=publish_update(root,state_ref,before["sha256"],"interrupted",{"diagnostic":diag,"resolution":resolution})
                    self.assertFalse(result["ordinary_success"])
                    self.assertFalse(result["transition_authorized"])
                    persisted=json.loads((root/state_ref).read_text(encoding="utf-8"))
                    self.assertEqual(persisted["current_state"],"IMPLEMENTATION")
                    # Only the real PRE baseline result is recorded; the interrupted
                    # implementer dispatch itself must leave no result.
                    self.assertEqual([e["dispatch_id"] for e in
                        persisted["execution"]["project_knowledge"]["results"]], [pre_did])
                    self.assertNotIn("partial_recovery",persisted["execution"]["project_knowledge"])
                    self.assertEqual(json.loads((root/resolution["ref"]).read_text(encoding="utf-8"))["partial_recovery"],partial)
                    retry=copy.deepcopy(dispatch);retry["dispatch_id"]="impl-retry"
                    retry_ref=save(folder+"retry-dispatch.json",retry)
                    self.assertEqual(prepare(root,persisted,{"dispatch":retry_ref,"allowed_paths":[source]})["boundary"]["attempt"],2)
                    cancel_terminal(resolution)
                    self.assertEqual(historical(root,persisted)["resolution_count"],2)
                    terminal_state=save(state_ref,persisted)
                    binding_diag=save(folder+"terminal-binding-recovery.json",retained_binding(root,persisted,{})["diagnostic"])
                    released=publish_update(root,state_ref,terminal_state["sha256"],"recover-binding",{"diagnostic":binding_diag})
                    self.assertEqual(released["outcome"],"binding_recovered")
                    self.assertIsNone(current_binding(root,workflow))
                    residue=folder+".venv/recovery-cache.txt"
                    ws.write(residue,"disposable recovery residue")
                    protected={p["ref"]:(root/p["ref"]).read_bytes() for p in (partial,diag,resolution,binding_diag,terminal,recovery_diag)}
                    from runtime_state_publication import publication_guard
                    with publication_guard(root/state_ref):
                        concurrent=subprocess.run([sys.executable,str(REPO_ROOT/".agents/scripts/prune_runtime_artifacts.py"),
                            "--root",str(root),"--workflow-id",workflow,"--apply","--json"],
                            capture_output=True,text=True,encoding="utf-8")
                        self.assertEqual(concurrent.returncode,2,concurrent.stderr+concurrent.stdout)
                        self.assertTrue((root/residue).exists())
                    prune=subprocess.run([sys.executable,str(REPO_ROOT/".agents/scripts/prune_runtime_artifacts.py"),
                        "--root",str(root),"--workflow-id",workflow,"--apply","--json"],
                        capture_output=True,text=True,encoding="utf-8")
                    self.assertEqual(prune.returncode,0,prune.stderr+prune.stdout)
                    self.assertFalse((root/residue).exists())
                    for ref,raw in protected.items():
                        self.assertEqual((root/ref).read_bytes(),raw)
                    remove_git_dir(root/".git")
                    self.assertEqual(historical(root,persisted)["resolution_count"],2)
                    (root/terminal["ref"]).write_bytes(b"{}")
                    with self.assertRaises(CheckError):
                        historical(root,persisted)
                    continue
                ws.write(source, "approved fixture mutation\n")
                payload = build_result(root, workflow_id=workflow, changed_paths=[source],
                                       proposed_event=event)
                payload["result"]["impact_handoff"]["changed_files"] = [source]
                ret = save(folder+"return.json", payload)
                ordinary = save(folder+"ordinary.json", build_evidence(
                    baseline_ref=request["baseline"]["ref"], actual_changed_paths=[source],
                    gate_paths_read=[GATE]))
                code, report, _ = build_report(argparse.Namespace(dispatch=dispatch_ref["ref"], result=ret["ref"],
                                boundary_evidence=ordinary["ref"]), root)
                self.assertEqual(code, 0, report)
                acceptance = save(folder+"acceptance.json", report)
                persisted = json.loads((root / state_ref).read_text(encoding="utf-8"))
                if name == "wf_feature_development":
                    # W03a: invalid candidates and pre-CAS failures must not
                    # expose an ordinary index or close the armed boundary.
                    from knowledge_core import pointer
                    before_bytes = (root/state_ref).read_bytes()
                    expected = sha256(before_bytes)
                    request = {"boundary": request["boundary"], "return": ret, "ordinary_evidence": ordinary}
                    malformed = save(folder+"malformed-return.json", {})
                    with self.assertRaises(CheckError):
                        publish_update(root,state_ref,expected,"finalize-return",{**request,"return":malformed})
                    self.assertEqual((root/state_ref).read_bytes(),before_bytes)
                    # RT-09: each content-addressed evidence store can fail
                    # before or after its immutable write. State is the only
                    # logical commit point; orphan evidence is never accepted.
                    import knowledge_provenance as closure_provenance
                    original_store=closure_provenance.store
                    for kind in ("finalization-acceptance","finalization-receipt",
                                 "finalization-journal","finalization-journaled-resolution"):
                        for after_write in (False,True):
                            with self.subTest(evidence_kind=kind,after_write=after_write):
                                hits=[]
                                def fail_store(r,w,k,v,**kwargs):
                                    if k!=kind:
                                        return original_store(r,w,k,v,**kwargs)
                                    hits.append(k)
                                    if after_write:
                                        original_store(r,w,k,v,**kwargs)
                                    raise OSError("closure evidence store fault")
                                with patch.object(closure_provenance,"store",side_effect=fail_store):
                                    with self.assertRaisesRegex(OSError,"closure evidence store fault"):
                                        publish_update(root,state_ref,expected,"finalize-return",request)
                                self.assertEqual(hits,[kind])
                                self.assertEqual((root/state_ref).read_bytes(),before_bytes)
                    # Exercise the real caller CLI without minting evidence or
                    # invoking the publisher from the request-only preflight.
                    build_source=save(folder+"closure-build-finalization.json",{"fields":request})
                    names_before=set((root/folder).iterdir())
                    def closure_cli(phase,source_ref):
                        proc=subprocess.run([sys.executable,str(REPO_ROOT/".agents/scripts/knowledge_runtime.py"),
                            "--root",str(root),"--state",state_ref,"--phase",phase,
                            "--preflight-operation","finalize-return","--expected-state-sha256",expected,
                            "--core-request",source_ref["ref"]],capture_output=True,text=True,encoding="utf-8")
                        self.assertEqual(proc.returncode,0,proc.stdout+proc.stderr)
                        return json.loads(proc.stdout)
                    built=closure_cli("core-request-build",build_source)
                    self.assertEqual(built["request"],request)
                    self.assertEqual(set((root/folder).iterdir()),names_before)
                    preflight_ref=save(folder+"closure-preflight-finalization.json",built["request"])
                    names_before=set((root/folder).iterdir())
                    preview=closure_cli("core-request-preflight",preflight_ref)
                    self.assertEqual(preview["validation_scope"],"request_and_pinned_bytes_only")
                    self.assertFalse(preview["transition_authorized"])
                    self.assertEqual(set((root/folder).iterdir()),names_before)
                    self.assertEqual((root/state_ref).read_bytes(),before_bytes)
                    with patch("knowledge_activation.replace_locked",side_effect=OSError("pre-CAS fixture fault")):
                        with self.assertRaises(OSError):
                            publish_update(root,state_ref,expected,"finalize-return",request)
                    self.assertEqual((root/state_ref).read_bytes(),before_bytes)
                    from knowledge_finalization import read_prepared, prepared_status
                    journal_ref, prepared = read_prepared(root,workflow,request["boundary"])
                    self.assertEqual(prepared["source_state_sha256"],expected)
                    self.assertEqual(prepared["request"],request)
                    self.assertEqual(prepared_status(root,persisted,request["boundary"])["status"],"prepared")
                    # W01b.5: immutable stop fencing must not overwrite the
                    # prepared journal's exact runtime-state preimage.
                    from knowledge_recovery import stop_fence_status
                    from check_knowledge_targets import canonical_digest as stop_history_digest
                    prepared_confirmation=save(folder+"prepared-stop-confirmation.json",{
                        "contract":"knowledge-core-outstanding-stop-confirmation/v1",
                        "workflow_id":workflow,"decision":"cancel",
                        "from_state":"IMPLEMENTATION","state_sha256":expected,
                        "history_digest":stop_history_digest(persisted["history"]),
                        "intent":persisted["execution"]["project_knowledge"]["intent"],
                        "boundary":request["boundary"],
                        "claim":persisted["execution"]["project_knowledge"].get("dispatch_claim"),
                        "native_owner":boundary.get("native_owner"),
                        "owner_epoch":boundary.get("owner_epoch"),
                        "user_message":"User cancel; preserve prepared original return and journal"
                    })
                    prepared_stop_request={"boundary":request["boundary"],
                                           "confirmation":prepared_confirmation}
                    # This legacy unbound fixture must not bootstrap stop
                    # authority from an unsigned synthetic owner identity.
                    with self.assertRaisesRegex(CheckError,
                            "Stop requires verified bound owner, epoch and approved intent"):
                        publish_update(root,state_ref,expected,"request-stop",
                                       prepared_stop_request)
                    self.assertEqual((root/state_ref).read_bytes(),before_bytes)
                    self.assertIsNone(stop_fence_status(root,workflow))
                    self.assertEqual(prepared_status(root,persisted,request["boundary"])["status"],"prepared")
                    journal_bytes = (root/journal_ref["ref"]).read_bytes()
                    alias = save(folder+"return-alias.json",payload)
                    with self.assertRaisesRegex(CheckError,"original input or state preimage"):
                        publish_update(root,state_ref,expected,"finalize-return",{**request,"return":alias})
                    with self.assertRaisesRegex(CheckError,"Prepared finalization holds ordinary publication"):
                        publish_transition(root,state_ref,expected,{"candidate":save(folder+"prepared-ordinary.json",persisted)},update=True)
                    self.assertEqual((root/state_ref).read_bytes(),before_bytes)
                    self.assertEqual((root/journal_ref["ref"]).read_bytes(),journal_bytes)
                    from knowledge_activation import _temporary as stage_temp
                    original_return=(root/ret["ref"]).read_bytes()
                    def tamper_after_stage(parent,raw):
                        temp=stage_temp(parent,raw)
                        (root/ret["ref"]).write_bytes(b"{}")
                        return temp
                    try:
                        with patch("knowledge_activation._temporary",side_effect=tamper_after_stage):
                            with self.assertRaises(CheckError):
                                publish_update(root,state_ref,expected,"finalize-return",request)
                    finally:
                        (root/ret["ref"]).write_bytes(original_return)
                    self.assertEqual((root/state_ref).read_bytes(),before_bytes)
                    self.assertEqual((root/journal_ref["ref"]).read_bytes(),journal_bytes)
                    # RT-10: mutate only disposable fixture evidence after
                    # staging. The original persisted state must not commit.
                    def corrupt_journal_after_stage(parent,raw):
                        temp=stage_temp(parent,raw)
                        (root/journal_ref["ref"]).write_bytes(b"{}")
                        return temp
                    try:
                        with patch("knowledge_activation._temporary",side_effect=corrupt_journal_after_stage):
                            with self.assertRaises(CheckError):
                                publish_update(root,state_ref,expected,"finalize-return",request)
                    finally:
                        (root/journal_ref["ref"]).write_bytes(journal_bytes)
                    self.assertEqual((root/state_ref).read_bytes(),before_bytes)
                    # Inject owner drift precisely at the pre-CAS validator,
                    # not during the initial proposal/finalization checks.
                    import knowledge_core as closure_core
                    original_verify=closure_core.verify_finalization_before_cas
                    def owner_drift_at_cas(*args,**kwargs):
                        with patch("knowledge_lifecycle.current_binding",
                                   return_value={"session_sha256":"e"*64}):
                            return original_verify(*args,**kwargs)
                    with patch.object(closure_core,"verify_finalization_before_cas",side_effect=owner_drift_at_cas):
                        with self.assertRaises(CheckError):
                            publish_update(root,state_ref,expected,"finalize-return",request)
                    self.assertEqual((root/state_ref).read_bytes(),before_bytes)
                    self.assertEqual((root/journal_ref["ref"]).read_bytes(),journal_bytes)
                    with patch("knowledge_activation._sync_dir",side_effect=OSError("post-CAS fixture fault")):
                        with self.assertRaises(OSError):
                            publish_update(root,state_ref,expected,"finalize-return",request)
                    committed_bytes=(root/state_ref).read_bytes()
                    current=sha256(committed_bytes)
                    self.assertNotEqual(current,expected)
                    request_ref = save(folder+"finalize-request.json",request)
                    proc = subprocess.run([sys.executable,str(REPO_ROOT/".agents/scripts/knowledge_runtime.py"),
                        "--root",str(root),"--state",state_ref,"--phase","activation-publish",
                        "--publish-operation","finalize-return","--expected-state-sha256",current,
                        "--core-request",request_ref["ref"]],capture_output=True,text=True,encoding="utf-8")
                    self.assertEqual(proc.returncode,0,proc.stdout+proc.stderr)
                    committed = json.loads(proc.stdout)
                    self.assertEqual(committed["outcome"],"already_committed")
                    self.assertEqual(committed["state_sha256"],current)
                    self.assertEqual((root/state_ref).read_bytes(),committed_bytes)
                    with patch("knowledge_activation.replace_locked",side_effect=AssertionError("replay must not publish")):
                        replay=publish_update(root,state_ref,current,"finalize-return",request)
                    self.assertEqual(replay["resolution"],committed["resolution"])
                    with self.assertRaisesRegex(CheckError,"original input"):
                        publish_update(root,state_ref,current,"finalize-return",{**request,"return":alias})
                    self.assertEqual((root/state_ref).read_bytes(),committed_bytes)
                    with patch("knowledge_lifecycle.current_binding",return_value={"session_sha256":"e"*64}):
                        with self.assertRaises(CheckError):
                            publish_update(root,state_ref,current,"finalize-return",request)
                    self.assertEqual((root/state_ref).read_bytes(),committed_bytes)
                    self.assertFalse(committed["retry_safe"])
                    acceptance = committed["acceptance"]
                    request.update(receipt=committed["receipt"],resolution=committed["resolution"])
                    resolution = pointer(root,workflow,request["resolution"])
                    self.assertEqual(committed["journal"],journal_ref)
                    self.assertEqual(resolution["finalization_journal"],journal_ref)
                    self.assertEqual((root/journal_ref["ref"]).read_bytes(),journal_bytes)
                    proposal = {"receipt":pointer(root,workflow,request["receipt"])}
                    after = json.loads((root/state_ref).read_bytes())
                    self.assertEqual(len([e for e in after["metadata"]["raw_context"]["agent_outputs"]
                                          if e.get("dispatch_id")==dispatch["dispatch_id"]]),1)
                    self.assertEqual(len(after["execution"]["project_knowledge"]["boundary_history"]),
                                     len(persisted["execution"]["project_knowledge"]["boundary_history"])+1)
                else:
                    persisted["metadata"]["raw_context"]["agent_outputs"].append({
                        "result_contract": "result-contract/v1", "dispatch_id": dispatch["dispatch_id"],
                        "agent": dispatch["agent"], "variant": dispatch["variant"],
                        "result_ref": ret["ref"], "acceptance_ref": acceptance["ref"]})
                    before=save(state_ref,persisted)
                    if name=="wf_bug_resolving":
                        from knowledge_core import pointer
                        original_index=copy.deepcopy(persisted["metadata"]["raw_context"]["agent_outputs"])
                        request={"boundary":request["boundary"],"return":ret,
                                 "ordinary_evidence":ordinary,"acceptance":acceptance}
                        raw_before=(root/state_ref).read_bytes()
                        hold_request={"boundary":request["boundary"],"reason":"Original checker input unavailable"}
                        # W01b.5: stop before legacy indexed reconciliation,
                        # retaining original evidence/index/owner until exact finalization.
                        from check_knowledge_targets import canonical_digest as stop_history_digest
                        old_indexed_bytes=(root/state_ref).read_bytes()
                        stop_confirm=save(folder+"indexed-stop-confirmation.json",{
                            "contract":"knowledge-core-outstanding-stop-confirmation/v1",
                            "workflow_id":workflow,"decision":"cancel",
                            "from_state":"IMPLEMENTATION","state_sha256":sha256(old_indexed_bytes),
                            "history_digest":stop_history_digest(persisted["history"]),
                            "intent":persisted["execution"]["project_knowledge"]["intent"],
                            "boundary":request["boundary"],
                            "claim":persisted["execution"]["project_knowledge"].get("dispatch_claim"),
                            "native_owner":boundary.get("native_owner"),
                            "owner_epoch":boundary.get("owner_epoch"),
                            "user_message":"Explicit cancel; keep indexed unresolved return evidence"
                        })
                        # Preserve unbound legacy lane: no retroactive stop
                        # authority, no state/index/provenance rewrite.
                        with self.assertRaisesRegex(CheckError,
                                "Stop requires verified bound owner, epoch and approved intent"):
                            publish_update(root,state_ref,sha256(old_indexed_bytes),
                                "request-stop",{"boundary":request["boundary"],"confirmation":stop_confirm})
                        self.assertEqual((root/state_ref).read_bytes(),old_indexed_bytes)
                        self.assertEqual(persisted["metadata"]["raw_context"]["agent_outputs"],
                                         original_index)
                        # Exercise actual missing evidence, retaining the index.
                        original_ordinary=(root/ordinary["ref"]).read_bytes()
                        (root/ordinary["ref"]).unlink()
                        try:
                            with patch("knowledge_activation.replace_locked",side_effect=AssertionError("hold cannot replace state")):
                                hold=publish_update(root,state_ref,before["sha256"],"record-indexed-hold",hold_request)
                                repeat=publish_update(root,state_ref,before["sha256"],"record-indexed-hold",hold_request)
                            self.assertEqual(hold,repeat)
                            self.assertFalse(hold["retry_safe"])
                            self.assertFalse(hold["release_authorized"])
                            audit=pointer(root,workflow,hold["audit"])
                            self.assertFalse(audit["original_hashes_verified"])
                            self.assertEqual(audit["decision"],"retain_boundary_and_owner")
                            self.assertEqual(audit["index_rows"],[original_index[-1]])
                            self.assertIn(source,audit["retained_delta_paths"])
                            self.assertIsNone(audit["snapshot_error"])
                            self.assertEqual(audit["observed_snapshot"]["entries"][source]["sha256"],
                                             sha256((root/source).read_bytes()))
                            self.assertEqual(recovery_status(root,persisted)["indexed_hold"]["audit"],hold["audit"])
                            with self.assertRaisesRegex(CheckError,"retain original audit"):
                                publish_update(root,state_ref,before["sha256"],"record-indexed-hold",
                                    {**hold_request,"reason":"replace audit"})
                            changed=copy.deepcopy(persisted)
                            changed["metadata"]["raw_context"]["agent_outputs"].pop()
                            with self.assertRaisesRegex(CheckError,"must be retained"):
                                publish_transition(root,state_ref,before["sha256"],
                                    {"candidate":save(folder+"remove-index.json",changed)},update=True)
                            self.assertEqual((root/state_ref).read_bytes(),raw_before)
                        finally:
                            (root/ordinary["ref"]).write_bytes(original_ordinary)
                        without_acceptance={k:v for k,v in request.items() if k!="acceptance"}
                        with self.assertRaisesRegex(CheckError,"original-evidence reconciliation"):
                            publish_update(root,state_ref,before["sha256"],"finalize-return",without_acceptance)
                        alias=save(folder+"acceptance-alias.json",report)
                        with self.assertRaisesRegex(CheckError,"exact supplied evidence"):
                            publish_update(root,state_ref,before["sha256"],"finalize-return",{**request,"acceptance":alias})
                        self.assertEqual((root/state_ref).read_bytes(),raw_before)
                        with patch("knowledge_activation.replace_locked",side_effect=OSError("indexed pre-CAS fault")):
                            with self.assertRaises(OSError):
                                publish_update(root,state_ref,before["sha256"],"finalize-return",request)
                        self.assertEqual((root/state_ref).read_bytes(),raw_before)
                        committed=publish_update(root,state_ref,before["sha256"],"finalize-return",request)
                        after=(root/state_ref).read_bytes()
                        self.assertEqual(json.loads(after)["metadata"]["raw_context"]["agent_outputs"],original_index)
                        self.assertEqual(committed["acceptance"],acceptance)
                        self.assertEqual(pointer(root,workflow,committed["journal"])["indexed_hold"],hold["audit"])
                        replay=publish_update(root,state_ref,sha256(after),"finalize-return",request)
                        self.assertEqual(replay["outcome"],"already_committed")
                        self.assertEqual((root/state_ref).read_bytes(),after)
                        request.update(receipt=committed["receipt"],resolution=committed["resolution"])
                        resolution=pointer(root,workflow,request["resolution"])
                        proposal={"receipt":pointer(root,workflow,request["receipt"])}
                    else:
                        request = {"return": ret, "ordinary_evidence": ordinary, "acceptance": acceptance}
                        proposal = resolve(root, persisted, request)
                        request["receipt"] = save(folder+"receipt.json", proposal["receipt"])
                        resolution = {**proposal["resolution"], "receipt": request["receipt"]}
                        request["resolution"] = save(folder+"resolution.json", resolution)
                        committed = publish_update(root, state_ref, before["sha256"], "commit", request)
                self.assertTrue(committed["ordinary_success"])
                self.assertFalse(committed["transition_authorized"])
                persisted = json.loads((root / state_ref).read_text(encoding="utf-8"))
                self.assertIsNone(persisted["execution"]["project_knowledge"]["outstanding_boundary"])
                self.assertNotIn("dispatch_claim", persisted["execution"]["project_knowledge"])
                self.assertEqual(persisted["current_state"], "IMPLEMENTATION")

                # v6 requires a complete ordinary chain to a real terminal, so
                # the accepted disabled-policy commit advances to TESTING and an
                # explicit never-dispatched recovery cancels the workflow.
                publish_advance(event, "TESTING")
                test_did = "testing-cancel-1-1"
                test_dispatch = build_dispatch(workflow_id=workflow, dispatch_id=test_did,
                    current_state="TESTING", agent="tester", variant="tester.verify",
                    allowed_events=["tests_passed", "testing_blocked"],
                    mutation_boundary={"ownership": "test_only", "write_intent": "test_artifacts",
                                       "baseline_required": True})
                test_dispatch["agent_config"]["repository_root"] = str(root)
                test_dispatch_ref = save(folder+"cancel-dispatch.json", test_dispatch)
                stage_tool("open", "--case-id", "VP-001", "--requirement-id", "REQ-001",
                    "--testing-source-state", persisted["testing"]["source_state"],
                    "--report", persisted["artifacts"]["implementation_report"])
                persisted = json.loads((root / state_ref).read_text(encoding="utf-8"))
                test_request = {"dispatch": test_dispatch_ref, "allowed_paths": [verification]}
                test_proposal = prepare(root, persisted, test_request)
                test_request["baseline"] = save(folder+"cancel-baseline.json", test_proposal["baseline"])
                test_request["preflight"] = save(folder+"cancel-preflight.json", test_proposal["preflight"])
                test_boundary = dict(test_proposal["boundary"],
                    baseline=test_request["baseline"], preflight=test_request["preflight"])
                test_request["boundary"] = save(folder+"cancel-boundary.json", test_boundary)
                publish_update(root, state_ref, save(state_ref, persisted)["sha256"], "arm", test_request)
                persisted = json.loads((root / state_ref).read_text(encoding="utf-8"))
                cancel_diag = save(folder+"cancel-no-start.json", {
                    "contract": "knowledge-core-no-start/v1", "workflow_id": workflow,
                    "boundary": test_request["boundary"], "dispatch_id": test_did,
                    "outcome": "not_started", "source": "cooperating-dispatch-owner",
                    "reason": "fixture cancelled after verified disabled commit"})
                cancel_resolution = save(folder+"cancel-resolution.json",
                    no_start(root, persisted, {"diagnostic": cancel_diag})["resolution"])
                before = save(state_ref, persisted)
                publish_update(root, state_ref, before["sha256"], "no-start",
                    {"diagnostic": cancel_diag, "resolution": cancel_resolution})
                persisted = json.loads((root / state_ref).read_text(encoding="utf-8"))
                cancel_terminal(cancel_resolution)
                # PRE baseline, the accepted disabled commit, and the explicit
                # cancellation recovery are the only recorded resolutions.
                self.assertEqual(historical(root, persisted)["resolution_count"], 3)
                if name=="wf_bug_resolving":
                    audit_file=root/hold["audit"]["ref"]
                    original_audit=audit_file.read_bytes()
                    try:
                        audit_file.write_bytes(b"{}")
                        with self.assertRaisesRegex(CheckError,"SHA-256 mismatch"):
                            historical(root,persisted)
                    finally:
                        audit_file.write_bytes(original_audit)
                if name in ("wf_feature_development","wf_bug_resolving","wf_quick_update"):
                    altered=copy.deepcopy(persisted)
                    false_report=copy.deepcopy(report)
                    false_report["transition"]["proposed_event"]="blocked"
                    false_acceptance=save(folder+"false-acceptance.json",false_report)
                    false_receipt=copy.deepcopy(proposal["receipt"])
                    false_receipt["ordinary_acceptance"]=false_acceptance
                    false_receipt_ref=save(folder+"false-receipt.json",false_receipt)
                    false_resolution={**resolution,"acceptance":false_acceptance,"receipt":false_receipt_ref}
                    false_resolution_ref=save(folder+"false-resolution.json",false_resolution)
                    # The falsified row is the accepted disabled commit itself:
                    # boundary slot 1 (after the PRE baseline resolution) and
                    # its matching result index and ordinary index entry.
                    altered["execution"]["project_knowledge"]["boundary_history"][1]=false_resolution_ref
                    accepted_index=next(i for i,entry in enumerate(
                        altered["execution"]["project_knowledge"]["results"])
                        if entry["dispatch_id"]==dispatch["dispatch_id"])
                    altered["execution"]["project_knowledge"]["results"][accepted_index]["evidence"]=false_receipt_ref
                    output_index=next(i for i,entry in enumerate(
                        altered["metadata"]["raw_context"]["agent_outputs"])
                        if entry["dispatch_id"]==dispatch["dispatch_id"])
                    altered["metadata"]["raw_context"]["agent_outputs"][output_index]["acceptance_ref"]=false_acceptance["ref"]
                    expected_error=("Committed resolution differs from prepared finalization journal"
                                    if name in ("wf_feature_development","wf_bug_resolving") else "ordinary acceptance differs")
                    with self.assertRaisesRegex(CheckError,expected_error):
                        historical(root,altered)
                # Remove only this disposable fixture's Git metadata. Historical
                # verification must use retained hashes, not current Git replay.
                remove_git_dir(root / ".git")
                self.assertEqual(historical(root, persisted)["intent_count"], 1)
                if name == "wf_feature_development":
                    diagnostic = folder+"unlinked-diagnostic.json"
                    save(diagnostic, {"reason": "retained until certification"})
                    residue = folder+".venv/cache.txt"
                    ws.write(residue, "unreferenced disposable residue")
                    protected = {ref: (root / ref).read_bytes() for ref in (
                        diagnostic, claim["ref"], request["receipt"]["ref"], request["resolution"]["ref"],
                        ordinary["ref"], acceptance["ref"], ret["ref"])}
                    prune = subprocess.run([sys.executable, str(REPO_ROOT / ".agents/scripts/prune_runtime_artifacts.py"),
                        "--root", str(root), "--workflow-id", workflow, "--apply", "--json"],
                        capture_output=True, text=True, encoding="utf-8")
                    self.assertEqual(prune.returncode, 0, prune.stderr+prune.stdout)
                    self.assertEqual(json.loads(prune.stdout)["retention_mode"], "v6_candidate_conservative")
                    self.assertFalse((root / residue).exists())
                    for ref, raw in protected.items():
                        self.assertEqual((root / ref).read_bytes(), raw)
                    self.assertEqual(historical(root, persisted)["resolution_count"], 3)
                    (root / claim["ref"]).write_bytes(b"{}")
                    with self.assertRaises(CheckError):
                        historical(root, persisted)
                    ws.write(residue, "must survive refusal")
                    refused = subprocess.run([sys.executable, str(REPO_ROOT / ".agents/scripts/prune_runtime_artifacts.py"),
                        "--root", str(root), "--workflow-id", workflow, "--apply"],
                        capture_output=True, text=True, encoding="utf-8")
                    self.assertEqual(refused.returncode, 2, refused.stderr)
                    self.assertTrue((root / residue).exists())

    def historical_stage_fixture(self):
        """Retained PRE history that passes every upstream historical_stage check.

        Evidence pointers stay inside a disposable workflow evidence directory
        so the real historical readers, not mocks, drive the two lookup paths.
        """
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        workflow = WORKFLOW_ID
        folder = f".agents/orchestration/runtime/{workflow}-evidence/"

        def save(name, value):
            raw = canonical_bytes(value)
            ref = folder + name
            target = root / ref
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(raw)
            return {"ref": ref, "sha256": sha256(raw)}

        source = "src/refund/new.py"
        verification = "tests/test_refund.py"
        approval = {"status": "approved", "knowledge_approval_ref": "fixture-approval",
                    "approved_scope": [source], "approved_verification_scope": [verification]}
        schedule = {"writer_dispatch_id": "writer-1",
                    "before_writer_dispatch_ids": ["pre-1"]}
        intent = {"approval_ref": "fixture-approval",
                  "planned_paths": [source, verification],
                  "enabled": False, "staging_schedule": schedule}
        intent_ref = save("intent.json", intent)
        dispatch = {"result_contract": "result-contract/v1", "invocation_kind": "workflow",
                    "workflow_id": workflow, "current_state": "PRE_IMPLEMENT_TESTING",
                    "agent": "tester", "dispatch_id": "pre-1", "variant": "tester.pre",
                    "allowed_events": ["baseline_ready", "pre_testing_blocked"],
                    "mutation_boundary": {"ownership": "test_only",
                                          "write_intent": "test_artifacts",
                                          "baseline_required": True}}
        history = [{"sequence": 1, "from_state": "PLAN_REVIEW",
                    "to_state": "PRE_IMPLEMENT_TESTING"}]
        state = {"workflow_id": workflow, "workflow_name": "wf_quick_update",
                 "current_state": "PRE_IMPLEMENT_TESTING",
                 "active_agent": "tester", "history": history, "approval": approval}
        boundary = {
            "workflow_id": workflow, "contract": MUTATION,
            "state": "PRE_IMPLEMENT_TESTING", "role": "tester",
            "dispatch_id": "pre-1", "intent_digest": intent_ref["sha256"],
            "slot_id": logical_slot(state, intent_ref["sha256"]),
            "entry_sequence": len(history), "approval_snapshot": approval,
            "dispatch": save("dispatch.json", dispatch),
            "baseline": save("baseline.json", {}),
            "preflight": save("preflight.json", {
                "reconcile_contract": RECONCILE_CONTRACT,
                "runtime_gate": "knowledge-runtime-gate/v1", "phase": "preflight",
                "workflow_id": workflow, "intent_digest": intent_ref["sha256"],
                "enabled": False, "findings": [], "staging_schedule": schedule,
                "staging_amendment": None, "latest_result_sha256": None,
                "outcome": "ready", "transition_authorized": False,
                "pending": [{"code": "target_doc_pending"}]}),
            "intent_provenance": save("intent-provenance.json", {"intent": intent_ref}),
            "allowed_paths": [verification], "approval_ref": intent["approval_ref"],
            "scope_digest": canonical_digest(sorted(intent["planned_paths"])),
            "ownership": "test_only"}
        boundary_ref = save("boundary.json", boundary)
        return_ref = save("return.json", {
            "result_contract": "result-contract/v1", "variant": "tester.pre",
            "invocation_kind": "workflow", "dispatch_id": "pre-1", "agent": "tester",
            "executor_agent": "tester", "workflow_id": workflow,
            "current_state": "PRE_IMPLEMENT_TESTING",
            "proposed_event": "baseline_ready", "changed_paths": [], "gaps": [],
            "result": {"pre_test_report": {
                "status": "ready", "cycle_token": "pre-fixture",
                "report_ref": folder + "pre-test-report.md",
                "manifest_ref": folder + "base-spec-manifest.json"}}})
        acceptance_ref = save("acceptance.json", {
            "result_contract": "result-contract/v1", "dispatch_id": "pre-1",
            "variant": "tester.pre", "schema": {"outcome": "valid", "errors": []},
            "dispatch_boundary": {"outcome": "verified", "reasons": []},
            "transition": {"outcome": "not_evaluated",
                           "proposed_event": "baseline_ready",
                           "in_allowed_events": True},
            "transition_authorized": False})
        diagnostic_ref = save("ordinary-evidence.json", {
            "dispatch_id": "pre-1", "method": "baseline_comparison",
            "baseline_ref": boundary["baseline"]["ref"],
            "actual_changed_paths": [], "out_of_scope_paths": []})
        receipt_ref = save("receipt.json", {
            "reconcile_contract": RECONCILE_CONTRACT,
            "runtime_gate": "knowledge-runtime-gate/v1", "phase": "result",
            "workflow_id": workflow, "intent_digest": intent_ref["sha256"],
            "enabled": False, "findings": [], "staging_schedule": schedule,
            "staging_amendment": None, "latest_result_sha256": None,
            "outcome": "pending", "transition_authorized": False,
            "dispatch_id": "pre-1", "changed_paths": []})
        resolution = {"contract": RESOLUTION, "workflow_id": workflow,
                      "dispatch_id": "pre-1", "boundary": boundary_ref,
                      "outcome": "accepted", "diagnostic": diagnostic_ref,
                      "receipt": receipt_ref, "return": return_ref,
                      "acceptance": acceptance_ref}
        k = {"intent": intent_ref, "enabled": False, "staging_schedule": schedule,
             "boundary_history": [save("resolution.json", resolution)], "results": []}
        state["execution"] = {"project_knowledge": k}
        state["metadata"] = {"raw_context": {"agent_outputs": [{
            "result_contract": "result-contract/v1", "dispatch_id": "pre-1",
            "agent": "tester", "variant": "tester.pre",
            "result_ref": return_ref["ref"],
            "acceptance_ref": acceptance_ref["ref"]}]}}
        return {"root": root, "state": state, "intent": intent,
                "boundary": boundary, "resolution": resolution,
                "evidence": [boundary_ref, boundary["baseline"],
                             boundary["preflight"], boundary["intent_provenance"],
                             diagnostic_ref, receipt_ref, return_ref, acceptance_ref,
                             k["boundary_history"][0]]}

    def test_kgf_followup_historical_missing_intent_provenance_rejects(self):
        """VP-001 AC-001: absent boundary provenance rejects before schedule replay."""
        fixture = self.historical_stage_fixture()
        boundary = copy.deepcopy(fixture["boundary"])
        boundary.pop("intent_provenance")
        with self.assertRaises(CheckError) as caught:
            historical_stage(fixture["root"], fixture["state"], fixture["intent"],
                             boundary, fixture["resolution"], None)
        self.assertEqual(caught.exception.code, "core_recovery_invalid")
        self.assertIn("provenance", str(caught.exception).lower())

    def test_kgf_followup_historical_missing_resolution_boundary_rejects(self):
        """VP-001 AC-002: absent matching boundary history rejects, not StopIteration."""
        fixture = self.historical_stage_fixture()
        state = copy.deepcopy(fixture["state"])
        state["execution"]["project_knowledge"]["boundary_history"] = []
        with self.assertRaises(CheckError) as caught:
            historical_stage(fixture["root"], state, fixture["intent"],
                             fixture["boundary"], fixture["resolution"], None)
        self.assertEqual(caught.exception.code, "core_recovery_invalid")
        self.assertIn("boundary_history", str(caught.exception))

    def test_kgf_followup_historical_valid_frontier_zero_preserved(self):
        """VP-003 AC-003: valid retained replay still accepts frontier zero unchanged."""
        fixture = self.historical_stage_fixture()
        protected = {ref["ref"]: (fixture["root"] / ref["ref"]).read_bytes()
                     for ref in fixture["evidence"]}
        historical_stage(fixture["root"], fixture["state"], fixture["intent"],
                         fixture["boundary"], fixture["resolution"], None)
        for ref, raw in protected.items():
            self.assertEqual((fixture["root"] / ref).read_bytes(), raw)

    def test_all_six_core_stages_accept_verified_success_and_failure(self):
        # The original staged matrix, now on one real active-v6 lifecycle:
        # PREPARE_CODEBASE/PRE/IMPLEMENTATION/TESTING/CODE_REVIEW/REMEDIATION
        # each take a verified failed return before the accepted one, through
        # the actual arm/claim/commit publishers and ordinary transitions.
        self.run_stages(lifecycle=True, active_v6=True, full_matrix=True)

    def test_candidate_approval_to_atomic_completion_with_actual_tester_open_close(self):
        self.run_stages(lifecycle=True,active_v6=True,incident_close=True)

    def test_w05a2b3_harness_normalized_lifecycle(self):
        self.run_stages(lifecycle=True,active_v6=True,capture="greenfield",harness_lifecycle=True,
                        closure_unindexed="default")

    def test_vp031_vp032_vp040_harness_full_correction_and_drain(self):
        self.run_stages(lifecycle=True, active_v6=True, capture="greenfield", harness_lifecycle=True,
                        revision_debt_probe=True)

    def test_vp001_vp029_harness_real_post_retry_and_history(self):
        self.run_stages(lifecycle=True, active_v6=True, capture="greenfield",
                        harness_lifecycle=True, harness_post_retry=True)

    def test_vp002_vp004_harness_real_exhausted_admission_and_blocked(self):
        self.run_stages(lifecycle=True, active_v6=True, capture="greenfield",
                        harness_lifecycle=True, harness_post_retry="exhausted")

    def test_vp033_harness_indexed_uncorrectable_retains_index_and_blocks(self):
        self.run_stages(lifecycle=True, active_v6=True, capture="greenfield",
                        harness_lifecycle=True, harness_indexed_uncorrectable=True)

    def test_vp033_harness_receipt_violation_is_uncorrectable(self):
        self.run_stages(lifecycle=True, active_v6=True, capture="greenfield",
                        harness_lifecycle=True, harness_indexed_uncorrectable="receipt")

    def test_vp034_harness_correction_exhaustion_real_recovery(self):
        self.run_stages(lifecycle=True, active_v6=True, capture="greenfield",
                        harness_lifecycle=True, harness_correction_exhausted=True)


    def test_candidate_review_findings_and_production_remediation(self):
        self.run_stages(lifecycle=True, active_v6=True, remediation="production")

    def test_candidate_review_findings_and_test_only_remediation(self):
        self.run_stages(lifecycle=True, active_v6=True, remediation="test")



    def test_candidate_advisor_only_findings_route(self):
        # Mock only the external checkpoint verdict; actual core result,
        # topology, transition publication, retest and completion are exercised.
        self.run_stages(lifecycle=True, active_v6=True, remediation="production", advisor_only=True)

    def test_candidate_blocked_reviewer_requires_native_marker(self):
        ws=Workspace(self,index=False)
        root=ws.root
        workflow=WORKFLOW_ID
        ref=f".agents/orchestration/runtime/{workflow}-evidence/advisor-concerns.json"
        state={"workflow_id":workflow,"execution":{"advisor_reconciliation":{"mode":"checkpoint","ledger_ref":ref}}}
        boundary={"cycle":2}
        marker={"invocation_key":"native-invocation","review_state":"CODE_REVIEW","dispatch_cycle":2,"state":"pending"}
        def persist():
            ws.write(ref,json.dumps({"workflow_id":workflow,"pending_review":marker}))
        persist()
        self.assertTrue(completed_blocked_review(root,state,boundary))
        marker["state"]="failed"
        persist()
        self.assertFalse(completed_blocked_review(root,state,boundary))
        marker["state"]="conflict"
        persist()
        with self.assertRaises(CheckError):
            completed_blocked_review(root,state,boundary)
        marker.update(state="pending",dispatch_cycle=1)
        persist()
        with self.assertRaises(CheckError):
            completed_blocked_review(root,state,boundary)

    # --- Slice 3 PRE representatives (isolated S, DEC-002 recipe) -------------------------------
    S_WORKFLOW_NAME = "wf_feature_development"

    def s_fixture(self, *, workflow_limit=None):
        """Private git root with a really bootstrapped, enabled S profile.

        The writer switch is patched in-process only; no real flex-v2 instance, no shared
        config. `workflow_limit` tightens only the per-workflow total in this private config copy.
        """
        from types import SimpleNamespace
        from knowledge_bootstrap import fragment as bootstrap_fragment, publish as bootstrap_publish
        from workflow_definition import S_CONTRACT_PROFILE
        ws = Workspace(self, index=False)
        root = ws.root
        with (root / ".git/info/exclude").open("a", encoding="utf-8") as handle:
            handle.write("\n.agents/orchestration/runtime/\n")
        shutil.copytree(REPO_ROOT / ".agents/orchestration", root / ".agents/orchestration",
                        ignore=shutil.ignore_patterns("runtime"), dirs_exist_ok=True)
        if workflow_limit is not None:
            config_path = root / ".agents/orchestration/orchestration.config.json"
            config = json.loads(config_path.read_text(encoding="utf-8"))
            config["retry_policy"]["workflows"][self.S_WORKFLOW_NAME]["limits"] = {
                "max_recovery_dispatches_per_workflow": workflow_limit}
            config_path.write_text(json.dumps(config, indent=2) + "\n", encoding="utf-8")
        workflow = WORKFLOW_ID
        model_text = (root / ".agents/orchestration" / self.S_WORKFLOW_NAME / "state-model.md").read_text(encoding="utf-8")
        pristine = json.loads(re.search(r"## Runtime state template[\s\S]*?```json\n([\s\S]*?)\n```", model_text).group(1))
        pristine.update(workflow_id=workflow, workflow_definition_version=6)
        pristine["execution"]["project_knowledge"] = bootstrap_fragment(None, profile=S_CONTRACT_PROFILE)
        pristine["metadata"]["updated_at"] = "2026-12-13T00:00:00+00:00"
        state_ref = f".agents/orchestration/runtime/{workflow}.json"
        raw = canonical_bytes(pristine)
        ws.write(state_ref, raw.decode("utf-8"))
        with patch("workflow_definition.S_PROFILE_WRITER_ENABLED", True):
            created = bootstrap_publish(root, state_ref, sha256(raw))
        self.assertEqual(created["outcome"], "ready")
        state = json.loads((root / state_ref).read_text(encoding="utf-8"))
        self.assertEqual(state["execution"]["project_knowledge"]["contract_profile"], S_CONTRACT_PROFILE)
        folder = f".agents/orchestration/runtime/{workflow}-evidence/"

        def save(name, value=None, *, raw=None):
            from knowledge_correction_lineage import canonical_bytes as lineage_bytes
            data = raw if raw is not None else lineage_bytes(value)
            path = root / (folder + name)
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
            return {"ref": folder + name, "sha256": sha256(data)}
        from knowledge_retry_policy import pinned_policy
        policy = pinned_policy(root, state["execution"]["project_knowledge"], workflow,
                               workflow_name=self.S_WORKFLOW_NAME)
        return SimpleNamespace(root=root, ws=ws, workflow=workflow, state=state, state_ref=state_ref,
                               folder=folder, save=save, policy=policy)

    def s_bootstrapped_knowledge(self, ws, name, workflow, *, workflow_limit=None):
        """Genuine creation of the isolated S fragment through the real bootstrap in a lifecycle workspace."""
        from knowledge_bootstrap import fragment as bootstrap_fragment, publish as bootstrap_publish
        from workflow_definition import S_CONTRACT_PROFILE
        root = ws.root
        config_ref = ".agents/orchestration/orchestration.config.json"
        shutil.copy2(REPO_ROOT / config_ref, root / config_ref)
        if workflow_limit is not None:
            # Tighten only this private copy's per-workflow total before the pin is created.
            config = json.loads((root / config_ref).read_text(encoding="utf-8"))
            config["retry_policy"]["workflows"][name]["limits"] = {"max_recovery_dispatches_per_workflow": workflow_limit}
            (root / config_ref).write_text(json.dumps(config, indent=2) + "\n", encoding="utf-8")
        with (root / ".git/info/exclude").open("a", encoding="utf-8") as handle:
            handle.write("\n" + config_ref + "\n")
        model_text = (root / ".agents/orchestration" / name / "state-model.md").read_text(encoding="utf-8")
        pristine = json.loads(re.search(r"## Runtime state template[\s\S]*?```json\n([\s\S]*?)\n```", model_text).group(1))
        pristine.update(workflow_id=workflow, workflow_definition_version=6)
        pristine["execution"]["project_knowledge"] = bootstrap_fragment(None, profile=S_CONTRACT_PROFILE)
        pristine["metadata"]["updated_at"] = "2026-10-24T12:00:00+00:00"
        ref = f".agents/orchestration/runtime/{workflow}.json"
        raw = canonical_bytes(pristine)
        ws.write(ref, raw.decode("utf-8"))
        created = bootstrap_publish(root, ref, sha256(raw))
        self.assertEqual(created["outcome"], "ready")
        return created["project_knowledge"]

    def test_s3b_vp001_s_creation_switch_off_refuses_and_explicit_on_creates_only_exact_pristine_s(self):
        """VP-001 / REQ-004: both switch states are fixture-isolated; the live S switch stays off and nothing flips the default."""
        import workflow_definition as wd
        from knowledge_bootstrap import fragment as bootstrap_fragment, publish as bootstrap_publish
        self.assertIs(wd.S_PROFILE_WRITER_ENABLED, False)  # the shipped value, independent of any patch below

        def fresh(project_knowledge):
            ws = Workspace(self, index=False)
            root = ws.root
            shutil.copytree(REPO_ROOT / ".agents/orchestration", root / ".agents/orchestration",
                            ignore=shutil.ignore_patterns("runtime"), dirs_exist_ok=True)
            model_text = (root / ".agents/orchestration" / self.S_WORKFLOW_NAME / "state-model.md").read_text(encoding="utf-8")
            pristine = json.loads(re.search(r"## Runtime state template[\s\S]*?```json\n([\s\S]*?)\n```", model_text).group(1))
            pristine.update(workflow_id=WORKFLOW_ID, workflow_definition_version=6)
            if project_knowledge is not None:
                pristine["execution"]["project_knowledge"] = project_knowledge
            pristine["metadata"]["updated_at"] = "2026-12-13T00:00:00+00:00"
            state_ref = f".agents/orchestration/runtime/{WORKFLOW_ID}.json"
            raw = canonical_bytes(pristine)
            ws.write(state_ref, raw.decode("utf-8"))
            return root, state_ref, raw

        def refused(switch, project_knowledge, label, *, harness=False):
            root, state_ref, raw = fresh(project_knowledge)
            with patch("workflow_definition.S_PROFILE_WRITER_ENABLED", switch), \
                    patch("workflow_definition.HARNESS_ENROLLMENT_ENABLED", harness):
                with self.assertRaises((CheckError, ValueError), msg=label):
                    bootstrap_publish(root, state_ref, sha256(raw))
            self.assertEqual((root / state_ref).read_bytes(), raw, label)
            evidence = root / f".agents/orchestration/runtime/{WORKFLOW_ID}-evidence"
            self.assertEqual(sorted(evidence.iterdir()) if evidence.exists() else [], [], label)

        exact = bootstrap_fragment(None, profile=wd.S_CONTRACT_PROFILE)
        with self.subTest(switch="off"):
            root, state_ref, raw = fresh(exact)
            with patch("workflow_definition.S_PROFILE_WRITER_ENABLED", False):
                with self.assertRaises((CheckError, ValueError)) as refusal:
                    bootstrap_publish(root, state_ref, sha256(raw))
            self.assertIn("S enrollment is disabled", str(refusal.exception))
            self.assertEqual((root / state_ref).read_bytes(), raw)
            evidence = root / f".agents/orchestration/runtime/{WORKFLOW_ID}-evidence"
            self.assertEqual(sorted(evidence.iterdir()) if evidence.exists() else [], [])
        with self.subTest(switch="on"):
            root, state_ref, raw = fresh(exact)
            with patch("workflow_definition.S_PROFILE_WRITER_ENABLED", True):
                created = bootstrap_publish(root, state_ref, sha256(raw))
            self.assertEqual(created["outcome"], "ready")
            pinned = created["project_knowledge"]
            self.assertEqual(pinned["contract_profile"], wd.S_CONTRACT_PROFILE)
            self.assertEqual(pinned["retry_policy"]["contract"], "knowledge-core-retry-policy/v2")
            published = (root / state_ref).read_bytes()
            with patch("workflow_definition.S_PROFILE_WRITER_ENABLED", False):  # replay is immutable and switch-independent
                replay = bootstrap_publish(root, state_ref, sha256(published))
            self.assertEqual(replay["project_knowledge"], pinned)
            self.assertEqual((root / state_ref).read_bytes(), published)
        with self.subTest(switch="on, unmarked fragment stays default"):
            root, state_ref, raw = fresh(None)
            with patch("workflow_definition.S_PROFILE_WRITER_ENABLED", True):
                created = bootstrap_publish(root, state_ref, sha256(raw))
            self.assertEqual(created["outcome"], "ready")
            self.assertIsNone(created["project_knowledge"].get("contract_profile"))
            self.assertNotIn("retry_policy", created["project_knowledge"])
        with self.subTest(switch="on, altered or competing selection"):
            refused(True, {**exact, "retry_policy": {}}, "altered S fragment")
            refused(True, {**exact, "worktree_identity": {}}, "S mixed with Harness identity")
            refused(True, exact, "competing Harness enrollment", harness=True)
        with self.subTest(switch="off, Harness conflict never flips the default"):
            refused(False, {**exact}, "held S with Harness enrollment", harness=True)
        self.assertIs(wd.S_PROFILE_WRITER_ENABLED, False)

    def s_classify(self, fx, subject="obligation-1"):
        """Genesis classification event of one independent root; returns (head pointer, root id)."""
        from knowledge_correction_lineage import DECISION_CONTRACT, EVENT_CONTRACT, root_id
        proofs = {name: fx.save(f"{subject}-{name}.json", {"subject": subject, "name": name})
                  for name in ("proof", "delta", "region", "before", "after")}
        frame = {"workflow_id": fx.workflow, "request_id": "classify-" + subject,
                 "policy_digest": canonical_digest(fx.policy), "prior_head": None, "after": 0,
                 "history_digest": canonical_digest([]), "state": "TESTING", "stage_entry": 1,
                 "intent_digest": "b" * 64, "slot_id": None, "role": None, "dispatch_id": None,
                 "root_ids": [], "stop_reasons": []}
        payload = {"contract": DECISION_CONTRACT, **frame, "kind": "classification", "approval": None,
                   "evidence": [proofs["proof"]],
                   "data": {"rule_code": "test.failure", "subject_kind": "obligation", "subject_id": subject,
                            "diagnosis": "fixture failure", "relation": "independent", "parent_root_ids": [],
                            "delta": proofs["delta"], "rule_region": proofs["region"],
                            "before_check": proofs["before"], "after_check": proofs["after"]}}
        payload_pointer = fx.save("classification-" + subject + ".json", payload)
        event = {"contract": EVENT_CONTRACT, **frame, "sequence": 1, "previous_digest": None,
                 "event_id": "event-" + subject, "parent_dispatch_id": None, "kind": "classification",
                 "payload": payload_pointer, "payload_digest": canonical_digest(payload),
                 "evidence": [proofs["proof"]]}
        return fx.save("correction-event-" + subject + ".json", event), root_id("test.failure", "obligation", subject)

    def s_dispatch(self, fx, records, did, *, slot="s", roots=(), outcome="failed", disposition="rejected",
                   role="tester", stage="TESTING"):
        """Append one closed (boundary, resolution) pair whose reservation the real replay derives."""
        from knowledge_retry_policy import empty_counts, replay, reservation
        view = replay(fx.policy, records)
        counts = view["slots"].get(slot, empty_counts(fx.policy))
        previous = next((r for b, r in reversed(records) if b["slot_id"] == slot), None)
        boundary = {"workflow_id": fx.workflow, "slot_id": slot, "dispatch_id": did, "role": role,
                    "state": stage, "intent_digest": "b" * 64, "attempt": counts["dispatches"] + 1}
        if roots:
            boundary["targeted_roots"] = sorted(roots)
        boundary["retry_reservation"] = reservation(fx.policy, counts, view["workflow_recovery"], boundary, previous)
        records.append((boundary, {"dispatch_id": did, "outcome": outcome, "return_disposition": disposition}))

    def s_nested_child(self, fx, parent, index, *, slot="s", roots=(), outcome="correction_failed",
                       role="tester", state="TESTING", parent_id=None):
        """One settled S correction child under its parent, as arm and commit retain it."""
        from knowledge_return_correction import BOUNDARY, RESOLUTION
        boundary = fx.save(f"{parent}-c{index}-boundary.json", {
            "contract": BOUNDARY, "workflow_id": fx.workflow, "parent_dispatch_id": parent_id or parent,
            "dispatch_id": f"{parent}-c{index}", "index": index, "role": role, "state": state,
            "intent_digest": "b" * 64, "mode": "default", "slot_id": slot, "root_ids": sorted(roots)})
        row = {"index": index, "boundary": boundary}
        if outcome is not None:
            row["resolution"] = fx.save(f"{parent}-c{index}-resolution.json", {
                "contract": RESOLUTION, "workflow_id": fx.workflow, "boundary": boundary,
                "dispatch_id": parent, "index": index, "outcome": outcome})
        return row

    def s_reopened(self, fx, head, lineage):
        """The persisted S state as a reader reopens it: pinned policy, decision head and child rows."""
        state = copy.deepcopy(fx.state)
        k = state["execution"]["project_knowledge"]
        k["correction_head"] = head
        k["correction_lineage"] = copy.deepcopy(lineage)
        return state

    def s_defer_head(self, fx, head, rid, records, boundary, subject):
        """Append one exactly approved `defer` event for `subject` after the settled records."""
        from knowledge_correction_lineage import DECISION_CONTRACT, EVENT_CONTRACT, project, read_chain
        from advisor_reconciliation_runtime import APPROVAL_CONTRACT
        proof = fx.save("defer-proof.json", {"independent": "check output", "subject": subject})
        frame = {"workflow_id": fx.workflow, "request_id": "defer-" + subject,
                 "policy_digest": canonical_digest(fx.policy), "prior_head": head, "after": len(records),
                 "history_digest": canonical_digest(records), "state": "TESTING", "stage_entry": 1,
                 "intent_digest": "b" * 64, "slot_id": records[-1][0]["slot_id"], "role": records[-1][0]["role"],
                 "dispatch_id": records[-1][0]["dispatch_id"], "root_ids": [rid], "stop_reasons": []}
        data = {"items": [{"gate": "TESTING", "cycle": 0, "boundary": boundary, "obligation_id": subject,
                           "category": "unmet_test", "impact": "one nonblocking verification shortfall",
                           "owner": "tester", "revisit_condition": "next release", "proof": proof}]}
        payload = {"contract": DECISION_CONTRACT, **frame, "kind": "defer", "approval": None,
                   "evidence": [proof], "data": data}
        # The subject digest binds the receipt minus its approval pointer.
        approval = fx.save("defer-approval.json", {
            "contract": APPROVAL_CONTRACT, "workflow_id": fx.workflow, "request_id": frame["request_id"],
            "confirmed": True, "user_text": "Yes, defer " + subject + " exactly.",
            "subject_digest": canonical_digest({k: v for k, v in payload.items() if k != "approval"})})
        payload["approval"] = approval
        payload_pointer = fx.save("defer-" + subject + ".json", payload)
        event = {"contract": EVENT_CONTRACT, **frame, "sequence": 2, "previous_digest": head["sha256"],
                 "event_id": "event-defer-" + subject, "parent_dispatch_id": None, "kind": "defer",
                 "payload": payload_pointer, "payload_digest": canonical_digest(payload), "evidence": [proof]}
        deferred_head = fx.save("correction-event-defer-" + subject + ".json", event)
        return deferred_head, data

    def test_slice3_review_prepare_admits_exactly_deferred_failed_post_and_retains_raw_failure(self):
        """VP-007/008: an exactly deferred eligible shortfall of a failed POST is an effective gate for review."""
        from knowledge_core import prepare, REVIEW
        from knowledge_correction_lineage import project, read_chain

        def reopened(tester_outcome):
            fx = self.s_fixture()
            head, rid = self.s_classify(fx, "VP-OBL-7")
            records = []
            self.s_dispatch(fx, records, "writer", slot="w", outcome="accepted", disposition="accepted",
                            role="implementer", stage="IMPLEMENTATION")
            self.s_dispatch(fx, records, "tester", slot="t", outcome=tester_outcome, disposition="accepted")
            boundary = fx.save("tester-boundary.json", records[-1][0])
            receipt_body = {"intent_digest": "b" * 64, "outcome": "passed"}
            committed = None
            if tester_outcome == "failed":
                # A failed final gate is only an effective gate over its really retained evidence: the
                # committed return, the test plan and report with an actual execution and one
                # nonblocking shortfall (test-artifact fixture repair; assertions unchanged).
                report = fx.save("tester-report.json", {
                    "case_results": [{"case_id": "VP-PASS", "result": "passed", "evidence_mode": "executed"},
                                     {"case_id": "VP-OBL-7", "result": "failed", "evidence_mode": "executed"}],
                    "failures": [{"case_id": "VP-OBL-7", "classification": "test_artifact"}]})
                plan = fx.save("tester-plan.json", {"selected_cases": {"direct": ["VP-PASS", "VP-OBL-7"]}})
                receipt_body.update(tester_delivery=report, tester_plan=plan)
                committed = fx.save("tester-return.json", {"proposed_event": "tests_failed"})
            receipt = fx.save("tester-receipt.json", receipt_body)
            writer_receipt = fx.save("writer-receipt.json", {"intent_digest": "b" * 64, "outcome": "passed"})
            records[-1][1].update(boundary=boundary, receipt=receipt, **{"return": committed or receipt})
            state = self.s_reopened(fx, head, {})
            k = state["execution"]["project_knowledge"]
            if tester_outcome == "failed":
                deferred_head, data = self.s_defer_head(fx, head, rid, records, boundary, "VP-OBL-7")
                k["correction_head"] = deferred_head
                events, resolve = read_chain(fx.root, fx.workflow, k)
                k["deferred_obligations"] = project(fx.policy, records, events, resolve)["deferred"]
            k["intent"] = {"ref": fx.folder + "intent.json", "sha256": "b" * 64}
            k["results"] = [{"dispatch_id": "writer", "evidence": writer_receipt},
                            {"dispatch_id": "tester", "evidence": receipt}]
            state["current_state"] = "CODE_REVIEW"
            state["history"] = [{"sequence": 1, "from_state": "TESTING", "to_state": "CODE_REVIEW"}]
            state["approval"] = {}
            state["metadata"] = {"raw_context": {"agent_outputs": []}}
            state["execution"]["review_cycle"] = 0
            dispatch = {"dispatch_id": "review-1"}
            request = {"dispatch": fx.save("review-dispatch.json", dispatch)}
            patches = (patch("knowledge_core.context", return_value=(k, {}, fx.workflow)),
                       patch("knowledge_core.closed", return_value=records),
                       patch("knowledge_core.dispatch_identity", return_value=(dispatch, "code_reviewer", "review_reports")),
                       patch("knowledge_core.reconcile", return_value={"snapshot_digest": "d" * 64}),
                       patch("knowledge_execution_units.current_projection", return_value={}),
                       patch("knowledge_execution_units.dispatch_fields", return_value={}),
                       patch("knowledge_staging_schedule.effective_schedule", return_value=(None, None)),
                       patch("knowledge_provenance.check_live", return_value=(request["dispatch"], None)))
            with contextlib.ExitStack() as stack:
                for item in patches:
                    stack.enter_context(item)
                return records, prepare(fx.root, state, request, review=True)
        # Prerequisite: with an accepted final TESTING the very same review preparation is admitted.
        records, ordinary = reopened("accepted")
        self.assertEqual(ordinary["boundary"]["contract"], REVIEW)
        try:
            records, admitted = reopened("failed")
        except CheckError as refusal:
            if "successful final testing" not in str(refusal):
                raise
            self.fail("review preparation refused an exactly deferred eligible shortfall: " + str(refusal))
        self.assertEqual(admitted["boundary"]["contract"], REVIEW)
        # The raw failure stays visible; the deferral never rewrites it.
        self.assertEqual(records[-1][1]["outcome"], "failed")

    def test_slice3_failed_dependent_replay_retains_one_charge_and_original_decision(self):
        """VP-009: an authorized correction that fails dependent replay is a retained charge, not a lost attempt."""
        from knowledge_activation import publish_update
        from knowledge_correction_lineage import REPLACEMENT_CONTRACT, project, read_chain
        from knowledge_transition_history import chain_replacements

        def attempt(dependent_replay_valid):
            fx = self.s_fixture()
            head, rid = self.s_classify(fx, "OBL-8")
            records = []
            self.s_dispatch(fx, records, "tester", slot="t", outcome="failed", disposition="accepted")
            records[-1][0]["entry_sequence"] = 0
            original = fx.save("decision-original.json", {"rationale": "mistaken"})
            replacement = fx.save("decision-replacement.json", {"rationale": "corrected"})
            notice = fx.save("decision-notice.json", {"contract": "knowledge-core-replacement-notice/v1"})
            state = self.s_reopened(fx, head, {})
            state["current_state"] = "CODE_REVIEW"
            state["history"] = [{"sequence": 1, "from_state": "TESTING", "event": "tests_passed",
                                 "to_state": "CODE_REVIEW", "guard": "g", "ordinary_decision": original}]
            state["execution"]["project_knowledge"]["intent"] = {"ref": fx.folder + "intent.json", "sha256": "b" * 64}
            owner = records[-1][0]
            frame = {"workflow_id": fx.workflow, "request_id": "replace-8", "policy_digest": canonical_digest(fx.policy),
                     "prior_head": head, "after": len(records), "history_digest": canonical_digest(records),
                     "state": "CODE_REVIEW", "stage_entry": 1, "intent_digest": "b" * 64,
                     "slot_id": owner["slot_id"], "role": owner["role"], "dispatch_id": owner["dispatch_id"],
                     "root_ids": [rid], "stop_reasons": []}
            receipt = fx.save("replacement-receipt.json", {
                **frame, "contract": REPLACEMENT_CONTRACT, "original": original, "original_digest": original["sha256"],
                "error": "mistaken rationale", "root_id": rid, "replacement": replacement, "affected_suffix": [],
                "authority_diff": {"before": "a" * 64, "after": "a" * 64}, "notification": notice, "approval": None})
            raw = canonical_bytes(state)
            fx.ws.write(fx.state_ref, raw.decode("utf-8"))
            dependent = (patch("knowledge_provenance.verify_effective", return_value=None) if dependent_replay_valid else
                         patch("knowledge_provenance.verify_effective",
                               side_effect=CheckError("provenance_invalid", "fabricated downstream proof")))
            with patch("knowledge_core.closed", return_value=records), \
                    patch("knowledge_activation.closed", return_value=records), \
                    patch("knowledge_activation.candidate", side_effect=lambda root, value: (
                        value["execution"]["project_knowledge"], fx.workflow)), \
                    patch("knowledge_transition_history.check_replacement", return_value=(original["sha256"], replacement)), \
                    dependent:
                try:
                    publish_update(fx.root, fx.state_ref, sha256(raw), "replace-decision", {"replacement": receipt})
                    refused = None
                except CheckError as error:
                    refused = error
                reopened = json.loads((fx.root / fx.state_ref).read_text(encoding="utf-8"))
                k = reopened["execution"]["project_knowledge"]
                events, resolve = read_chain(fx.root, fx.workflow, k)
                view = project(fx.policy, records, events, resolve)
                effective = chain_replacements(fx.root, fx.workflow, k)
            return refused, view, effective, original, replacement
        # Prerequisite: when the downstream proof replays, the replacement applies with exactly one charge.
        refused, view, effective, original, replacement = attempt(True)
        self.assertIsNone(refused)
        self.assertEqual(view["slot_spend"]["t"]["corrections"], 1)
        self.assertEqual(effective, {original["sha256"]: replacement})
        # A correction whose dependent replay fails still spends one logical correction and leaves the
        # original decision effective after the refusal is reopened.
        refused, view, effective, original, replacement = attempt(False)
        self.assertIsNotNone(refused)
        self.assertEqual(view["slot_spend"]["t"]["corrections"], 1)
        self.assertEqual(effective, {})

    def s_closed_fixture(self):
        """One closed, cooperating no-start parent that the real `closed` verifies end to end."""
        from knowledge_core import MUTATION
        from knowledge_retry_policy import empty_counts, reservation
        from knowledge_return_rejection import RESOLUTION_V2
        fx = self.s_fixture()
        boundary = {"contract": MUTATION, "workflow_id": fx.workflow, "dispatch_id": "parent", "slot_id": "s",
                    "role": "implementer", "state": "IMPLEMENTATION", "intent_digest": "b" * 64, "attempt": 1,
                    "native_owner": None, "dispatch": fx.save("parent-dispatch.json", {"dispatch_id": "parent"}),
                    "baseline": fx.save("parent-baseline.json", {"files": {}}),
                    "preflight": fx.save("parent-preflight.json", {"outcome": "ready"})}
        boundary["retry_reservation"] = reservation(fx.policy, empty_counts(fx.policy), 0, boundary, None)
        boundary_pointer = fx.save("parent-boundary.json", boundary)
        diagnostic = fx.save("parent-no-start.json", {
            "contract": "knowledge-core-no-start/v1", "workflow_id": fx.workflow, "boundary": boundary_pointer,
            "dispatch_id": "parent", "outcome": "not_started", "source": "cooperating-dispatch-owner",
            "reason": "owner declined before start"})
        entry = fx.save("parent-resolution.json", {
            "contract": RESOLUTION_V2, "workflow_id": fx.workflow, "boundary": boundary_pointer,
            "dispatch_id": "parent", "outcome": "not_started", "return_disposition": "not_delivered",
            "diagnostic": diagnostic, "claim": None, "native_lifecycle": None, "receipt": None,
            "return": None, "acceptance": None})
        state = copy.deepcopy(fx.state)
        k = state["execution"]["project_knowledge"]
        k["boundary_history"] = [entry]
        k["results"] = []
        return fx, state, k, boundary

    def test_slice3_closed_record_verification_refuses_corrupted_s_child_linkage(self):
        """VP-010/012: retained S lineage is verified by the closed-record reader; a corrupted child linkage is refused."""
        from knowledge_core import closed
        fx, state, k, boundary = self.s_closed_fixture()
        # Prerequisite: the intact closed parent verifies and carries no correction children.
        records = closed(fx.root, fx.workflow, k)
        self.assertEqual([b["dispatch_id"] for b, _ in records], ["parent"])
        self.assertEqual(k.get("correction_lineage", {}), {})
        # Corrupt only the child linkage: a charged child whose slot differs from its parent's.
        k["correction_lineage"] = {"parent": [self.s_nested_child(fx, "parent", 1, slot="other-slot")]}
        with self.assertRaises(CheckError):
            closed(fx.root, fx.workflow, k)

    def test_slice3_reviewer_findings_pinned_independently_reject_changed_findings_on_redelivery(self):
        """VP-011: format redelivery reproduces the pinned findings; a changed finding is refused."""
        from knowledge_core import REVIEW
        from knowledge_return_correction import S_FINDINGS, pin_review_findings, report_result, review_rows
        fx = self.s_fixture()
        findings = [{"id": "F-1", "content": "Nonblocking naming note", "severity": "Medium", "disposition": "nonblocking"},
                    {"id": "F-2", "content": "Missing explanatory comment", "severity": "Low", "disposition": "nonblocking"}]
        def report(items, *, fenced=False):
            body = json.dumps({"review_summary": {"assessment": "approved with notes"}, "review_findings": items},
                              indent=None if fenced else 2)
            return ("# Review\n\n```json\n" + body + "\n```\n").encode() if fenced else body.encode()
        original = fx.save("review-report.md", raw=report(findings))
        readiness = fx.save("review-readiness.json", {"outcome": "ready"})
        boundary = {"contract": REVIEW, "cycle": 0, "readiness": readiness, "snapshot_digest": "d" * 64}
        active = fx.save("review-boundary.json", boundary)
        claim = fx.save("review-claim.json", {"claim": "review-1"})
        state = copy.deepcopy(fx.state)
        k = state["execution"]["project_knowledge"]
        k.update(expected_review=active, dispatch_claim=claim)
        state["artifacts"] = {"review_report": original["ref"]}
        state["execution"]["review_cycle"] = 0

        def pin(items):
            rows = [{**row, "assessment": "approved with notes", "evidence": []} for row in review_rows(
                report_result(report(items)))]
            return fx.save("review-findings.json", {
                "contract": S_FINDINGS, "workflow_id": fx.workflow, "boundary": active, "claim": claim,
                "cycle": 0, "report": original, "findings": rows})
        with patch("knowledge_return_correction.context", return_value=(k, {}, fx.workflow)), \
                patch("knowledge_core.reconcile", return_value={"snapshot_digest": "d" * 64}), \
                patch("knowledge_core.same_reconciliation", return_value=True):
            pinned = pin_review_findings(fx.root, state, {"findings": pin(findings)})
            self.assertEqual([row["id"] for row in pinned["rows"]], ["F-1", "F-2"])
            # Format-only redelivery (different layout, same facts) reproduces the pinned facts.
            self.assertEqual(review_rows(report_result(report(list(reversed(findings)), fenced=True))), pinned["rows"])
            # Changed findings differ from the pinned facts.
            changed = [{**findings[0], "severity": "Low"}, findings[1]]
            self.assertNotEqual(review_rows(report_result(report(changed, fenced=True))), pinned["rows"])
            # A pin that disagrees with the actual review report cannot be established.
            with self.assertRaises(CheckError) as refused:
                pin_review_findings(fx.root, state, {"findings": pin(changed)})
            self.assertEqual(refused.exception.code, "correction_uncertain")

    def test_slice3_nested_third_round_produces_checkpoint_in_reopened_assessment(self):
        """VP-005: two settled rounds plus a verified nested third on one unresolved root ask after three."""
        from knowledge_runtime import correction_assessment
        fx = self.s_fixture()
        head, rid = self.s_classify(fx)
        records = []
        self.s_dispatch(fx, records, "i0")
        self.s_dispatch(fx, records, "c1", roots=(rid,))
        self.s_dispatch(fx, records, "c2", roots=(rid,))
        # Prerequisite: after exactly two settled rounds the root is open, charged twice, no stop yet.
        with patch("knowledge_core.closed", return_value=records):
            before = correction_assessment(fx.root, self.s_reopened(fx, head, {}))
        self.assertEqual(before["open_roots"], [rid])
        self.assertEqual(before["roots"][rid]["rounds"], 2)
        self.assertEqual(before["stop_reasons"], [])
        lineage = {"i0": [self.s_nested_child(fx, "i0", 1, roots=(rid,))]}
        with patch("knowledge_core.closed", return_value=records):
            after = correction_assessment(fx.root, self.s_reopened(fx, head, lineage))
        self.assertEqual(after["roots"][rid]["rounds"], 3)
        self.assertEqual(after["pending_checkpoint_root_ids"], [rid])
        self.assertIn("root_checkpoint", after["stop_reasons"])

    def test_slice3_tightened_workflow_total_used_by_nested_child_asks_at_ordinary_admission(self):
        """VP-006: a settled child spends the last tightened workflow allowance; the next ordinary correction asks."""
        from knowledge_correction_lineage import verify_state
        from knowledge_core import require_s_admission
        proposal = {"slot_id": "s", "role": "tester", "category": "correction"}

        def admission(limit):
            fx = self.s_fixture(workflow_limit=limit)
            head, rid = self.s_classify(fx)
            records = []
            self.s_dispatch(fx, records, "i0")
            lineage = {"i0": [self.s_nested_child(fx, "i0", 1, roots=(rid,))]}
            state = self.s_reopened(fx, head, lineage)
            k = state["execution"]["project_knowledge"]
            projection = verify_state(fx.root, fx.workflow, k, fx.policy, records)
            return fx, state, projection, {**proposal, "targeted_roots": [rid]}
        # Prerequisite: with the default total the very same ordinary admission is open.
        fx, state, projection, ordinary = admission(None)
        self.assertEqual(fx.policy["effective"]["max_recovery_dispatches_per_workflow"], 15)
        require_s_admission(fx.policy, ordinary, projection)
        fx, state, projection, ordinary = admission(1)
        self.assertEqual(fx.policy["effective"]["max_recovery_dispatches_per_workflow"], 1)
        with self.assertRaises(CheckError) as stop:
            require_s_admission(fx.policy, ordinary, projection)
        self.assertEqual(stop.exception.code, "core_retry_budget_exhausted")
        self.assertIn("workflow_exhausted", str(stop.exception))
        self.assertNotEqual(state["current_state"], "BLOCKED")

    def test_slice3_vp005_vp006_reopened_stop_report_matches_admission_and_offers_only_valid_options(self):
        """VP-005/006: the reopened assessment, admission and status agree on one stop; no automatic action."""
        from knowledge_correction_lineage import verify_state
        from knowledge_core import require_s_admission
        from knowledge_runtime import correction_assessment

        def reopened(limit):
            fx = self.s_fixture(workflow_limit=limit)
            head, rid = self.s_classify(fx)
            records = []
            self.s_dispatch(fx, records, "i0")
            lineage = {"i0": [self.s_nested_child(fx, "i0", 1, roots=(rid,))]}
            return fx, rid, records, head, lineage

        # Default total: one nested correction spent, no stop and only the stop option beyond the decisions.
        fx, rid, records, head, lineage = reopened(None)
        with patch("knowledge_core.closed", return_value=records):
            open_view = correction_assessment(fx.root, self.s_reopened(fx, head, lineage))
        self.assertEqual(open_view["stop_reasons"], [])
        self.assertEqual(open_view["workflow"], {"spend": 1, "limit": 15, "remaining": 14})
        self.assertEqual(open_view["options"], ["request-stop"])
        # Tightened total spent by that child: one stop with exactly the valid options, repeated on reopen.
        fx, rid, records, head, lineage = reopened(1)
        state = self.s_reopened(fx, head, lineage)
        with patch("knowledge_core.closed", return_value=records):
            first = correction_assessment(fx.root, state)
            second = correction_assessment(fx.root, self.s_reopened(fx, head, lineage))
            projection = verify_state(fx.root, fx.workflow, state["execution"]["project_knowledge"], fx.policy, records)
        self.assertEqual(first, second)
        self.assertEqual(first["stop_reasons"], ["workflow_exhausted"])
        self.assertEqual(first["workflow"], {"spend": 1, "limit": 1, "remaining": 0})
        self.assertEqual(first["open_roots"], [rid])
        self.assertEqual(first["roots"][rid]["rounds"], 1)
        self.assertEqual(first["slot_spend"], projection["slot_spend"])
        # A hard workflow stop cannot be acknowledged: continuation is not offered, a grant is.
        self.assertNotIn("record-correction-decision:continuation", first["options"])
        for option in ("extend-retry-budget", "record-correction-decision:redirect",
                       "record-correction-decision:defer", "request-stop"):
            self.assertIn(option, first["options"])
        # Admission refuses with the same stop, writes nothing and never enters BLOCKED.
        before = (fx.root / fx.state_ref).read_bytes()
        proposal = {"slot_id": "s", "role": "tester", "category": "correction", "targeted_roots": [rid]}
        with self.assertRaises(CheckError) as stop:
            require_s_admission(fx.policy, proposal, projection)
        self.assertEqual(stop.exception.code, "core_retry_budget_exhausted")
        self.assertIn("workflow_exhausted", str(stop.exception))
        self.assertEqual((fx.root / fx.state_ref).read_bytes(), before)
        self.assertNotEqual(state["current_state"], "BLOCKED")
        # The initial assignment of a fresh slot is never charged against the exhausted total.
        require_s_admission(fx.policy, {"slot_id": "fresh", "role": "tester", "category": "initial"}, projection)

    # --- Slice 3 final variants: common debt (VP-007), terminal gate (VP-008), replacement (VP-009) ---
    def s_gate(self, fx, *, gate="TESTING", rows=(), failures=(), selected=None, with_report=True,
               envelope=None, outcome="failed", findings=None, slot="g"):
        """One closed gate dispatch whose committed return, receipt, plan and report are really retained."""
        records = []
        role = "tester" if gate == "TESTING" else "code_reviewer"
        self.s_dispatch(fx, records, "gate", slot=slot, role=role, stage=gate, outcome=outcome,
                        disposition="accepted" if outcome in ("failed", "accepted") else "not_delivered")
        if gate == "CODE_REVIEW":
            records[-1][0]["cycle"] = 0
        boundary = fx.save("gate-boundary.json", records[-1][0])
        receipt_body = {"intent_digest": "b" * 64, "outcome": "passed"}
        if gate == "TESTING" and with_report:
            report = fx.save("gate-report.json", {"case_results": list(rows), "failures": list(failures)})
            plan = fx.save("gate-plan.json", {"selected_cases": {"direct": selected or [r["case_id"] for r in rows]}})
            receipt_body.update(tester_delivery=report, tester_plan=plan)
        receipt = fx.save("gate-receipt.json", receipt_body)
        if envelope is not None:
            payload = fx.save("gate-return.json", raw=envelope)
        elif gate == "TESTING":
            payload = fx.save("gate-return.json", {"proposed_event": "tests_failed"})
        else:
            payload = fx.save("gate-return.json", {
                "proposed_event": "findings_found",
                "result": {"review_summary": {"assessment": "approved with notes"}, **(findings or {})}})
        records[-1][1].update(boundary=boundary, receipt=receipt, **{"return": payload})
        if gate == "CODE_REVIEW":
            records[-1][1]["completed_review_cycle"] = 0
        return records, boundary

    def s_defer_decision(self, fx, boundary, items, *, approval_text=None, with_approval=True, proof_name="independent"):
        """A defer decision payload with its exactly bound verbatim approval, as `evaluate_deferred_items` reads it."""
        from knowledge_correction_lineage import DECISION_CONTRACT
        from advisor_reconciliation_runtime import APPROVAL_CONTRACT
        proof = fx.save(f"defer-{proof_name}.json", {"independent": "recorded command output"})
        rows = [{"gate": "TESTING", "cycle": 0, "boundary": boundary, "category": "unmet_test",
                 "impact": "one nonblocking shortfall", "owner": "tester", "revisit_condition": "next release",
                 "proof": proof, **item} for item in items]
        payload = {"contract": DECISION_CONTRACT, "kind": "defer", "request_id": "defer-" + proof_name,
                   "data": {"items": rows}, "approval": None}
        if with_approval:
            names = ", ".join(row["obligation_id"] for row in rows)
            approval = fx.save(f"defer-approval-{proof_name}.json", {
                "contract": APPROVAL_CONTRACT, "workflow_id": fx.workflow, "request_id": payload["request_id"],
                "confirmed": True, "user_text": approval_text or ("Yes, defer exactly " + names + "."),
                "subject_digest": canonical_digest({k: v for k, v in payload.items() if k != "approval"})})
            payload["approval"] = approval
        return payload

    def s_evaluate(self, fx, records, boundary, items, **kw):
        from advisor_reconciliation_runtime import evaluate_deferred_items
        state = self.s_reopened(fx, None, {})
        decision = self.s_defer_decision(fx, boundary, items, **kw)
        with patch("knowledge_core.closed", return_value=records):
            return evaluate_deferred_items(fx.root, state, decision)

    def test_slice3_vp007_only_proven_nonblocking_items_with_exact_approval_become_debt_once(self):
        """VP-007: each eligible kind yields exactly one debt row; duplicates and alternatives do not."""
        from advisor_reconciliation_runtime import item_key
        passed = {"case_id": "VP-PASS", "result": "passed", "evidence_mode": "executed"}
        eligible = {
            "unmet test": (dict(rows=[passed, {"case_id": "VP-X", "result": "failed", "evidence_mode": "executed"}],
                                failures=[{"case_id": "VP-X", "classification": "test_artifact"}]),
                           {"obligation_id": "VP-X", "category": "unmet_test"}),
            "environment check": (dict(rows=[passed, {"case_id": "VP-ENV", "result": "failed", "evidence_mode": "executed"}],
                                       failures=[{"case_id": "VP-ENV", "classification": "environment_or_tooling"}]),
                                  {"obligation_id": "VP-ENV", "category": "environment_check"}),
            "documentation": (dict(gate="CODE_REVIEW", findings={"documentation_comment_findings": [
                                  {"id": "DOC-1", "level": "Low"}]}),
                              {"obligation_id": "DOC-1", "category": "documentation", "gate": "CODE_REVIEW"}),
            "comment": (dict(gate="CODE_REVIEW", findings={"documentation_comment_findings": [
                            {"id": "CMT-1", "level": "Medium"}]}),
                        {"obligation_id": "CMT-1", "category": "comment", "gate": "CODE_REVIEW"}),
            "medium finding": (dict(gate="CODE_REVIEW", findings={"review_findings": [{"id": "F-M", "level": "Medium"}]}),
                               {"obligation_id": "F-M", "category": "review_finding", "gate": "CODE_REVIEW"}),
            "low finding": (dict(gate="CODE_REVIEW", findings={"review_findings": [{"id": "F-L", "level": "Low"}]}),
                            {"obligation_id": "F-L", "category": "review_finding", "gate": "CODE_REVIEW"}),
        }
        for label, (gate, item) in eligible.items():
            with self.subTest(label=label):
                fx = self.s_fixture()
                records, boundary = self.s_gate(fx, **gate)
                rows = self.s_evaluate(fx, records, boundary, [item])
                self.assertEqual(len(rows), 1)
                self.assertEqual(rows[0]["obligation_id"], item["obligation_id"])
                self.assertEqual(rows[0]["key"], item_key(fx.workflow, {**rows[0]}))
                # The same item twice in one decision is a duplicate, never a second debt.
                with self.assertRaises(CheckError) as duplicate:
                    self.s_evaluate(fx, records, boundary, [item, item], proof_name="duplicate")
                self.assertEqual(duplicate.exception.code, "correction_defer_ineligible")
                # No advisor enrollment is implied or required for the common evaluation.
                self.assertNotIn("advisor_reconciliation", self.s_reopened(fx, None, {})["execution"])

    def test_slice3_vp007_ineligible_items_and_unproven_approvals_stay_required(self):
        """VP-007: blocking, unproven, altered or blanket-approved items are refused and nothing becomes debt."""
        failing = lambda klass: dict(
            rows=[{"case_id": "VP-X", "result": "failed", "evidence_mode": "executed"}],
            failures=[{"case_id": "VP-X", "classification": klass}])
        item = {"obligation_id": "VP-X", "category": "unmet_test"}
        review = lambda level, **flag: dict(gate="CODE_REVIEW", findings={"review_findings": [
            {"id": "F-1", "level": level, **flag}]})
        review_item = {"obligation_id": "F-1", "category": "review_finding", "gate": "CODE_REVIEW"}
        scenarios = {
            "production defect": (failing("production_code"), item, {}),
            "unknown classification": (failing("unknown"), item, {}),
            "unclassified failure": (dict(rows=[{"case_id": "VP-X", "result": "failed", "evidence_mode": "executed"}]), item, {}),
            "high finding": (review("High"), review_item, {}),
            "critical finding": (review("Critical"), review_item, {}),
            "blocking flag": (review("Low", blocking=True), review_item, {}),
            "missing receipt report": (dict(rows=[], with_report=False), {"obligation_id": "missing_test_report",
                                                                          "category": "unmet_test"}, {}),
            "bad envelope": (dict(envelope=b"not a result envelope"), item, {}),
            "unknown lifecycle": (dict(**failing("test_artifact"), outcome="interrupted"), item, {}),
            "wrong category": (failing("environment_or_tooling"), item, {}),
            "not a shortfall": (failing("test_artifact"), {"obligation_id": "VP-OTHER", "category": "unmet_test"}, {}),
            "absent approval": (failing("test_artifact"), item, {"with_approval": False}),
            "blanket approval": (failing("test_artifact"), item, {"approval_text": "Defer everything that is left."}),
            "unknown category": (failing("test_artifact"), {**item, "category": "convenience"}, {}),
        }
        for label, (gate, entry, options) in scenarios.items():
            with self.subTest(label=label):
                fx = self.s_fixture()
                records, boundary = self.s_gate(fx, **gate)
                before = (fx.root / fx.state_ref).read_bytes()
                with self.assertRaises(CheckError) as refused:
                    self.s_evaluate(fx, records, boundary, [entry], **options)
                self.assertIn(refused.exception.code, ("correction_defer_ineligible", "correction_approval_invalid"), label)
                self.assertEqual((fx.root / fx.state_ref).read_bytes(), before)
        # Altered evidence: the approved decision no longer replays once the retained report changes.
        fx = self.s_fixture()
        records, boundary = self.s_gate(fx, **failing("test_artifact"))
        self.assertEqual(len(self.s_evaluate(fx, records, boundary, [item], proof_name="intact")), 1)
        report = fx.root / (fx.folder + "gate-report.json")
        report.write_bytes(report.read_bytes().replace(b"test_artifact", b"production_code"))
        with self.assertRaises(CheckError):
            self.s_evaluate(fx, records, boundary, [item], proof_name="altered")
        # Independent proof must not be the approval, the boundary or the committed return itself.
        fx = self.s_fixture()
        records, boundary = self.s_gate(fx, **failing("test_artifact"))
        from advisor_reconciliation_runtime import evaluate_deferred_items
        for label, forbidden in (("the boundary", boundary), ("the return", records[-1][1]["return"])):
            payload = self.s_defer_decision(fx, boundary, [item], proof_name="reuse")
            payload["data"]["items"][0]["proof"] = forbidden
            payload["approval"] = None
            approval = fx.save("proof-approval.json", {
                "contract": "knowledge-core-correction-approval/v1", "workflow_id": fx.workflow,
                "request_id": payload["request_id"], "confirmed": True, "user_text": "Yes, defer exactly VP-X.",
                "subject_digest": canonical_digest({k: v for k, v in payload.items() if k != "approval"})})
            payload["approval"] = approval
            with patch("knowledge_core.closed", return_value=records), self.assertRaises(CheckError, msg=label):
                evaluate_deferred_items(fx.root, self.s_reopened(fx, None, {}), payload)

    def s_prepare_review(self, *, rows, failures=(), selected=None, with_report=True, defer=True, cycle=0,
                         max_cycles=None):
        """Real review preparation over a failed TESTING gate, optionally with its exact defer decision."""
        from knowledge_core import prepare
        from knowledge_correction_lineage import project, read_chain
        fx = self.s_fixture()
        head, rid = self.s_classify(fx, "VP-OBL-8")
        records = []
        self.s_dispatch(fx, records, "writer", slot="w", outcome="accepted", disposition="accepted",
                        role="implementer", stage="IMPLEMENTATION")
        gate_records, boundary = self.s_gate(fx, rows=rows, failures=failures, selected=selected,
                                             with_report=with_report, slot="t")
        records.extend(gate_records)
        receipt = records[-1][1]["receipt"]
        writer_receipt = fx.save("writer-receipt.json", {"intent_digest": "b" * 64, "outcome": "passed"})
        state = self.s_reopened(fx, head, {})
        k = state["execution"]["project_knowledge"]
        if defer:
            deferred_head, _ = self.s_defer_head(fx, head, rid, records, boundary, "VP-OBL-8")
            k["correction_head"] = deferred_head
            events, resolve = read_chain(fx.root, fx.workflow, k)
            k["deferred_obligations"] = project(fx.policy, records, events, resolve)["deferred"]
        k["intent"] = {"ref": fx.folder + "intent.json", "sha256": "b" * 64}
        k["results"] = [{"dispatch_id": "writer", "evidence": writer_receipt},
                        {"dispatch_id": "tester", "evidence": receipt}]
        state["current_state"] = "CODE_REVIEW"
        state["history"] = [{"sequence": 1, "from_state": "TESTING", "to_state": "CODE_REVIEW"}]
        state["approval"] = {}
        state["metadata"] = {"raw_context": {"agent_outputs": []}}
        state["execution"]["review_cycle"] = cycle
        if max_cycles is not None:
            state["execution"]["max_review_cycles"] = max_cycles
        dispatch = {"dispatch_id": "review-1"}
        request = {"dispatch": fx.save("review-dispatch.json", dispatch)}
        patches = (patch("knowledge_core.context", return_value=(k, {}, fx.workflow)),
                   patch("knowledge_core.closed", return_value=records),
                   patch("knowledge_core.dispatch_identity", return_value=(dispatch, "code_reviewer", "review_reports")),
                   patch("knowledge_core.reconcile", return_value={"snapshot_digest": "d" * 64}),
                   patch("knowledge_execution_units.current_projection", return_value={}),
                   patch("knowledge_execution_units.dispatch_fields", return_value={}),
                   patch("knowledge_staging_schedule.effective_schedule", return_value=(None, None)),
                   patch("knowledge_provenance.check_live", return_value=(request["dispatch"], None)))
        with contextlib.ExitStack() as stack:
            for item in patches:
                stack.enter_context(item)
            return records, prepare(fx.root, state, request, review=True)

    def test_slice3_vp008_review_admission_needs_actual_execution_every_shortfall_and_no_blocking_item(self):
        """VP-008: only a fully deferred, nonblocking, actually executed failed final gate reaches review."""
        from knowledge_core import REVIEW
        executed = [{"case_id": "VP-PASS", "result": "passed", "evidence_mode": "executed"},
                    {"case_id": "VP-OBL-8", "result": "failed", "evidence_mode": "executed"}]
        nonblocking = [{"case_id": "VP-OBL-8", "classification": "test_artifact"}]
        records, admitted = self.s_prepare_review(rows=executed, failures=nonblocking)
        self.assertEqual(admitted["boundary"]["contract"], REVIEW)
        # The raw failed result is retained verbatim next to the effective admission.
        self.assertEqual(records[-1][1]["outcome"], "failed")
        refused_scenarios = {
            "no defer decision": dict(rows=executed, failures=nonblocking, defer=False),
            "unresolved production defect": dict(rows=executed, failures=[
                {"case_id": "VP-OBL-8", "classification": "production_code"}]),
            "no actual final execution": dict(rows=[
                {"case_id": "VP-PASS", "result": "passed", "evidence_mode": "reused"},
                {"case_id": "VP-OBL-8", "result": "failed", "evidence_mode": "reused"}], failures=nonblocking),
            "required test report missing": dict(rows=executed, failures=nonblocking, with_report=False),
            "second shortfall not individually deferred": dict(rows=[
                *executed, {"case_id": "VP-OTHER", "result": "failed", "evidence_mode": "executed"}],
                failures=[*nonblocking, {"case_id": "VP-OTHER", "classification": "test_artifact"}]),
        }
        for label, options in refused_scenarios.items():
            with self.subTest(label=label):
                try:
                    self.s_prepare_review(**options)
                except CheckError as refusal:
                    self.assertTrue(str(refusal), label)
                else:
                    self.fail(f"review preparation admitted a gate with fault: {label}")

    def test_slice3_vp008_terminal_report_shows_each_debt_item_in_state_order_with_verbatim_approval(self):
        """VP-008: the final report must carry every debt item, in state order, with its literal approval."""
        from advisor_reconciliation_runtime import verify_deferred_report
        from knowledge_correction_lineage import project, read_chain
        fx = self.s_fixture()
        head, rid = self.s_classify(fx, "VP-OBL-9")
        gate_records, boundary = self.s_gate(
            fx, rows=[{"case_id": "VP-PASS", "result": "passed", "evidence_mode": "executed"},
                      {"case_id": "VP-OBL-9", "result": "failed", "evidence_mode": "executed"}],
            failures=[{"case_id": "VP-OBL-9", "classification": "test_artifact"}], slot="t2")
        deferred_head, data = self.s_defer_head(fx, head, rid, gate_records, boundary, "VP-OBL-9")
        state = self.s_reopened(fx, deferred_head, {})
        k = state["execution"]["project_knowledge"]
        events, resolve = read_chain(fx.root, fx.workflow, k)
        debt = project(fx.policy, gate_records, events, resolve)["deferred"]
        self.assertEqual([row["obligation_id"] for row in debt], ["VP-OBL-9"])
        item = debt[0]
        text = ("# Final report\n" + "\n".join((item["obligation_id"], item["impact"], item["owner"],
                                                 item["revisit_condition"], "Yes, defer VP-OBL-9 exactly.")) + "\n")
        fx.ws.write(fx.folder + "final-report.md", text)
        state["artifacts"] = {"final_report": fx.folder + "final-report.md"}
        pin = verify_deferred_report(fx.root, state, debt)
        self.assertEqual(pin["ref"], fx.folder + "final-report.md")
        # A retained pin replays the exact bytes shown at completion, not the live file.
        self.assertEqual(verify_deferred_report(fx.root, state, debt, pin=pin), pin)
        for label, mutated in (("omits the impact", text.replace(item["impact"], "")),
                               ("omits the verbatim approval", text.replace("Yes, defer VP-OBL-9 exactly.", "")),
                               ("reorders owner before impact", "\n".join([item["obligation_id"], item["owner"],
                                                                            item["impact"], item["revisit_condition"],
                                                                            "Yes, defer VP-OBL-9 exactly."]))):
            with self.subTest(label=label):
                fx.ws.write(fx.folder + "final-report.md", mutated)
                with self.assertRaises(CheckError):
                    verify_deferred_report(fx.root, state, debt)
        # A changed live report cannot satisfy the retained pin.
        with self.assertRaises(CheckError):
            verify_deferred_report(fx.root, state, debt, pin=pin)

    def s_replacement(self, mode):
        """One S replacement publication of a settled ordinary decision; returns every observation."""
        from knowledge_activation import publish_update
        from knowledge_correction_lineage import REPLACEMENT_CONTRACT, project, read_chain
        from knowledge_transition_history import ReplayFailure, chain_replacements
        fx = self.s_fixture()
        head, rid = self.s_classify(fx, "OBL-8")
        records = []
        self.s_dispatch(fx, records, "tester", slot="t", outcome="failed", disposition="accepted")
        records[-1][0]["entry_sequence"] = 0
        original = fx.save("decision-original.json", {"rationale": "mistaken"})
        replacement = fx.save("decision-replacement.json", {"rationale": "corrected"})
        notice = fx.save("decision-notice.json", {"contract": "knowledge-core-replacement-notice/v1"})
        state = self.s_reopened(fx, head, {})
        state["current_state"] = "CODE_REVIEW"
        state["history"] = [{"sequence": 1, "from_state": "TESTING", "event": "tests_passed",
                             "to_state": "CODE_REVIEW", "guard": "g", "ordinary_decision": original}]
        state["execution"]["project_knowledge"]["intent"] = {"ref": fx.folder + "intent.json", "sha256": "b" * 64}
        owner = records[-1][0]
        frame = {"workflow_id": fx.workflow, "request_id": "replace-8", "policy_digest": canonical_digest(fx.policy),
                 "prior_head": head, "after": len(records), "history_digest": canonical_digest(records),
                 "state": "CODE_REVIEW", "stage_entry": 1, "intent_digest": "b" * 64,
                 "slot_id": owner["slot_id"], "role": owner["role"], "dispatch_id": owner["dispatch_id"],
                 "root_ids": [rid], "stop_reasons": []}
        receipt = fx.save("replacement-receipt.json", {
            **frame, "contract": REPLACEMENT_CONTRACT, "original": original, "original_digest": original["sha256"],
            "error": "mistaken rationale", "root_id": rid, "replacement": replacement, "affected_suffix": [],
            "authority_diff": {"before": "a" * 64, "after": "a" * 64}, "notification": notice, "approval": None})
        raw = canonical_bytes(state)
        fx.ws.write(fx.state_ref, raw.decode("utf-8"))
        check = {"applied": dict(return_value=(original["sha256"], replacement)),
                 "downstream": dict(return_value=(original["sha256"], replacement)),
                 "replay_failure": dict(side_effect=ReplayFailure("correction_replacement_invalid", "downstream replay differs")),
                 "structural": dict(side_effect=CheckError("correction_replacement_invalid", "authority changed without approval"))}[mode]
        verify = (patch("knowledge_provenance.verify_effective", side_effect=CheckError("provenance_invalid", "fabricated downstream proof"))
                  if mode == "downstream" else patch("knowledge_provenance.verify_effective", return_value=None))
        def publish(expected):
            try:
                return publish_update(fx.root, fx.state_ref, expected, "replace-decision", {"replacement": receipt}), None
            except CheckError as error:
                return None, error
        def observe(records):
            current = json.loads((fx.root / fx.state_ref).read_text(encoding="utf-8"))["execution"]["project_knowledge"]
            events, resolve = read_chain(fx.root, fx.workflow, current)
            return project(fx.policy, records, events, resolve), chain_replacements(fx.root, fx.workflow, current)
        with patch("knowledge_core.closed", return_value=records), \
                patch("knowledge_activation.closed", return_value=records), \
                patch("knowledge_activation.candidate", side_effect=lambda root, value: (
                    value["execution"]["project_knowledge"], fx.workflow)), \
                patch("knowledge_transition_history.check_replacement", **check), verify:
            baseline = observe(records)
            first_result, first_error = publish(sha256(raw))
            after_bytes = (fx.root / fx.state_ref).read_bytes()
            view, effective = observe(records)
            replay_result, replay_error = publish(sha256(after_bytes))
            replayed_bytes = (fx.root / fx.state_ref).read_bytes()
            replay_view, replay_effective = observe(records)
        return dict(fx=fx, rid=rid, original=original, replacement=replacement, raw=raw, baseline=baseline[0],
                    first=(first_result, first_error), view=view, effective=effective, after_bytes=after_bytes,
                    replay=(replay_result, replay_error), replayed_bytes=replayed_bytes, replay_view=replay_view,
                    replay_effective=replay_effective)

    def test_slice3_vp009_applied_and_validated_failed_replacement_each_charge_once_and_replay_inert(self):
        """VP-009: applied and validated-failed publications both spend +1 total, root and slot; replay is inert."""
        for mode in ("applied", "downstream", "replay_failure"):
            with self.subTest(mode=mode):
                seen = self.s_replacement(mode)
                base, view, rid = seen["baseline"], seen["view"], seen["rid"]
                self.assertEqual(base["workflow_spend"], 0)
                self.assertEqual(view["workflow_spend"], base["workflow_spend"] + 1)
                self.assertEqual(view["root_spend"][rid], base["root_spend"][rid] + 1)
                self.assertEqual(view["slot_spend"]["t"]["corrections"], base["slot_spend"]["t"]["corrections"] + 1)
                # No role ran: no dispatch or execution was reserved for the logical correction.
                self.assertEqual(view["slot_spend"]["t"]["dispatches"], base["slot_spend"]["t"]["dispatches"])
                self.assertEqual(view["slot_spend"]["t"]["executions"], base["slot_spend"]["t"]["executions"])
                disposition = "applied" if mode == "applied" else "validated_failed"
                self.assertEqual([row["disposition"] for row in view["replacements"]], [disposition])
                if mode == "applied":
                    self.assertIsNone(seen["first"][1])
                    self.assertEqual(seen["effective"], {seen["original"]["sha256"]: seen["replacement"]})
                else:
                    # The refusal is a settled charged disposition; the original decision stays effective.
                    self.assertIsNotNone(seen["first"][1])
                    self.assertEqual(seen["effective"], {})
                # Exact replay is inert: no append, no second charge, identical bytes and projection.
                self.assertEqual(seen["replayed_bytes"], seen["after_bytes"])
                self.assertEqual(seen["replay_view"], view)
                self.assertEqual(seen["replay_effective"], seen["effective"])
                if mode == "applied":
                    self.assertEqual(seen["replay"][0]["outcome"], "decision_already_replaced")
                else:
                    self.assertIsNotNone(seen["replay"][1])
                    self.assertEqual(seen["replay"][1].code, seen["first"][1].code)

    def test_slice3_vp009_structural_authority_or_approval_defects_are_refused_uncharged(self):
        """VP-009: a replacement that is not admissible (rights change without approval) costs nothing."""
        seen = self.s_replacement("structural")
        self.assertIsNotNone(seen["first"][1])
        self.assertEqual(seen["first"][1].code, "correction_replacement_invalid")
        self.assertEqual(seen["after_bytes"], seen["raw"])
        self.assertEqual(seen["view"], seen["baseline"])
        self.assertEqual(seen["view"]["workflow_spend"], 0)
        self.assertEqual(seen["view"]["replacements"], [])
        self.assertEqual(seen["effective"], {})

    # --- Slice 3 final variants: indexed/sealed lineage (VP-010) and reviewer correction (VP-011) ---
    def test_slice3_vp010_retained_correction_lineage_charges_once_and_refuses_each_corruption(self):
        """VP-010/012: the S lineage reader accepts only children bound to their parent, slot, role, state and index."""
        from knowledge_correction_lineage import verify_state
        def reopened():
            fx = self.s_fixture()
            head, rid = self.s_classify(fx)
            records = []
            self.s_dispatch(fx, records, "i0")
            return fx, head, rid, records
        fx, head, rid, records = reopened()
        def verify(lineage, fx=fx, head=head, records=records):
            state = self.s_reopened(fx, head, lineage)
            return verify_state(fx.root, fx.workflow, state["execution"]["project_knowledge"], fx.policy, records)
        intact = {"i0": [self.s_nested_child(fx, "i0", 1, roots=(rid,))]}
        first = verify(intact)
        # The settled child is charged once against total, root and slot; replay reads the same projection.
        self.assertEqual((first["workflow_spend"], first["root_spend"][rid], first["slot_spend"]["s"]["corrections"]),
                         (1, 1, 1))
        self.assertEqual(first["pending"], [])
        self.assertEqual(verify(intact), first)
        corrupted = {
            "child slot differs from its parent": {"i0": [self.s_nested_child(fx, "i0", 1, slot="other-slot", roots=(rid,))]},
            "child role differs from its parent": {"i0": [self.s_nested_child(fx, "i0", 1, role="implementer", roots=(rid,))]},
            "child state differs from its parent": {"i0": [self.s_nested_child(fx, "i0", 1, state="CODE_REVIEW", roots=(rid,))]},
            "child names another parent": {"i0": [self.s_nested_child(fx, "i0", 1, parent_id="someone-else", roots=(rid,))]},
            "child index skips its predecessor": {"i0": [{**self.s_nested_child(fx, "i0", 1, roots=(rid,)), "index": 2}]},
            "lineage names a dispatch that was never reserved": {"ghost": [self.s_nested_child(fx, "ghost", 1, roots=(rid,))]},
            "child targets an unknown root": {"i0": [self.s_nested_child(fx, "i0", 1, roots=("unknown-root",))]},
        }
        for label, lineage in corrupted.items():
            with self.subTest(label=label):
                with self.assertRaises(CheckError):
                    verify(lineage)
        # A removed child proof is refused as unknown provenance, never read as success.
        removed = {"i0": [self.s_nested_child(fx, "i0", 1, roots=(rid,))]}
        (fx.root / removed["i0"][0]["boundary"]["ref"]).unlink()
        with self.assertRaises(CheckError):
            verify(removed)
        # A started child that has not settled keeps its reservation: the charge is retained, not dropped.
        fx, head, rid, records = reopened()
        started = {"i0": [self.s_nested_child(fx, "i0", 1, roots=(rid,), outcome=None)]}
        view = verify(started, fx, head, records)
        self.assertEqual((view["workflow_spend"], view["root_spend"][rid], view["pending"]), (1, 1, ["i0-c1"]))
        # The retained closed parent still verifies end to end without any correction child.
        from knowledge_core import closed
        closed_fx, _, k, _ = self.s_closed_fixture()
        self.assertEqual([b["dispatch_id"] for b, _ in closed(closed_fx.root, closed_fx.workflow, k)], ["parent"])

    def s_review_pin_fixture(self):
        from knowledge_core import REVIEW
        from knowledge_return_correction import S_FINDINGS, report_result, review_rows
        fx = self.s_fixture()
        findings = [{"id": "F-1", "content": "Nonblocking naming note", "severity": "Medium", "disposition": "nonblocking"},
                    {"id": "F-2", "content": "Missing explanatory comment", "severity": "Low", "disposition": "nonblocking"}]
        def report(items, *, fenced=False):
            body = json.dumps({"review_summary": {"assessment": "approved with notes"}, "review_findings": items},
                              indent=None if fenced else 2)
            return ("# Review\n\n```json\n" + body + "\n```\n").encode() if fenced else body.encode()
        original = fx.save("review-report.md", raw=report(findings))
        readiness = fx.save("review-readiness.json", {"outcome": "ready"})
        active = fx.save("review-boundary.json", {"contract": REVIEW, "cycle": 0, "readiness": readiness,
                                                  "snapshot_digest": "d" * 64})
        claim = fx.save("review-claim.json", {"claim": "review-1"})
        state = copy.deepcopy(fx.state)
        k = state["execution"]["project_knowledge"]
        k.update(expected_review=active, dispatch_claim=claim)
        state["artifacts"] = {"review_report": original["ref"]}
        state["execution"]["review_cycle"] = 0
        def pin(items, **overrides):
            rows = [{**row, "assessment": "approved with notes", "evidence": []}
                    for row in review_rows(report_result(report(items)))]
            body = {"contract": S_FINDINGS, "workflow_id": fx.workflow, "boundary": active, "claim": claim,
                    "cycle": 0, "report": original, "findings": rows, **overrides}
            return fx.save("review-findings.json", body)
        return fx, state, findings, report, pin

    def test_slice3_vp011_format_correction_keeps_only_the_independently_pinned_findings(self):
        """VP-011: reformatting and duplicate redelivery keep the pinned facts; any changed fact is refused."""
        from knowledge_return_correction import pin_review_findings, report_result, review_rows
        fx, state, findings, report, pin = self.s_review_pin_fixture()
        k = state["execution"]["project_knowledge"]
        with patch("knowledge_return_correction.context", return_value=(k, {}, fx.workflow)), \
                patch("knowledge_core.reconcile", return_value={"snapshot_digest": "d" * 64}), \
                patch("knowledge_core.same_reconciliation", return_value=True):
            pinned = pin_review_findings(fx.root, state, {"findings": pin(findings)})
            rows = pinned["rows"]
            # Formatting and ordering never change the facts; a duplicate corrected return is identical.
            for layout in (report(findings, fenced=True), report(list(reversed(findings)), fenced=True),
                           report(findings), report(findings)):
                self.assertEqual(review_rows(report_result(layout)), rows)
            self.assertEqual(pin_review_findings(fx.root, state, {"findings": pin(findings)})["rows"], rows)
            # Every changed, removed or added fact differs from the pinned rows.
            changes = {
                "severity changed": [{**findings[0], "severity": "Low"}, findings[1]],
                "content changed": [{**findings[0], "content": "Rewritten"}, findings[1]],
                "disposition changed": [{**findings[0], "disposition": "blocking"}, findings[1]],
                "finding removed": [findings[0]],
                "finding added": [*findings, {"id": "F-3", "content": "New", "severity": "Low", "disposition": "nonblocking"}],
                "identity changed": [{**findings[0], "id": "F-9"}, findings[1]],
            }
            for label, items in changes.items():
                with self.subTest(label=label):
                    self.assertNotEqual(review_rows(report_result(report(items, fenced=True))), rows)
                    # A pin that disagrees with the actual review report cannot be established.
                    with self.assertRaises(CheckError) as refused:
                        pin_review_findings(fx.root, state, {"findings": pin(items)})
                    self.assertEqual(refused.exception.code, "correction_uncertain")
            # Wrong reviewer or cycle: a pin bound to another claim or cycle is not the pinned review.
            other_claim = fx.save("other-review-claim.json", {"claim": "someone-else"})
            for label, overrides in (("another reviewer claim", {"claim": other_claim}), ("another cycle", {"cycle": 2})):
                with self.subTest(label=label):
                    with self.assertRaises(CheckError):
                        pin_review_findings(fx.root, state, {"findings": pin(findings, **overrides)})
            # Missing evidence: the report the findings name is not the retained one.
            with self.assertRaises(CheckError):
                pin_review_findings(fx.root, state, {"findings": pin(findings, report=fx.save("elsewhere.md", raw=b"x"))})
            # Mutating the retained report file changes the evidence the pin names.
            (fx.root / state["artifacts"]["review_report"]).write_bytes(b"{}")
            with self.assertRaises(CheckError):
                pin_review_findings(fx.root, state, {"findings": pin(findings)})

    def test_slice3_vp011_review_accounting_uses_cycles_with_default_three_and_a_lower_cap(self):
        """VP-011: genuine reviews are counted as cycles; the fourth default cycle and a lower cap are refused."""
        from knowledge_core import REVIEW
        executed = [{"case_id": "VP-PASS", "result": "passed", "evidence_mode": "executed"},
                    {"case_id": "VP-OBL-8", "result": "failed", "evidence_mode": "executed"}]
        nonblocking = [{"case_id": "VP-OBL-8", "classification": "test_artifact"}]
        for cycle in (0, 1, 2):
            with self.subTest(default_cycle=cycle):
                _, admitted = self.s_prepare_review(rows=executed, failures=nonblocking, cycle=cycle)
                self.assertEqual((admitted["boundary"]["contract"], admitted["boundary"]["cycle"]), (REVIEW, cycle))
        for label, options in (("fourth default cycle", {"cycle": 3}),
                               ("lower configured cap", {"cycle": 2, "max_cycles": 2}),
                               ("cap of one", {"cycle": 1, "max_cycles": 1})):
            with self.subTest(label=label):
                with self.assertRaises(CheckError) as refused:
                    self.s_prepare_review(rows=executed, failures=nonblocking, **options)
                self.assertIn("Review cycle limit exhausted", str(refused.exception))
        _, admitted = self.s_prepare_review(rows=executed, failures=nonblocking, cycle=1, max_cycles=2)
        self.assertEqual(admitted["boundary"]["cycle"], 1)

    # --- Review remediation 1: detecting checks on real isolated-S lifecycle captures ------------
    def test_rr1_vp001_cr001_classification_causal_proof_is_resolved_on_publication_and_retained_replay(self):
        """Only distinct, resolvable, digest-true causal proof separates roots; retained replay re-reads it."""
        from knowledge_correction_lineage import read_chain, root_id
        fx = SLifecycle(self, "s_pre_open_testing")
        self.assertEqual(fx.fresh_verify(), {"ok": True})
        self.assertGreaterEqual(len(closed(fx.root, fx.workflow, fx.knowledge())), 2)  # real PRE and IMPLEMENTATION history

        def proofs(subject, **override):
            made = {name: fx.save(f"{subject}-{name}.json", {"subject": subject, "name": name, "nonce": subject + name})
                    for name in ("support", "delta", "rule_region", "before_check", "after_check")}
            made.update(override)
            return made

        def classify(request_id, subject, made, *, diagnosis=None):
            data = {"rule_code": "test.failure", "subject_kind": "obligation", "subject_id": subject,
                    "diagnosis": diagnosis or "failure of " + subject, "relation": "independent",
                    "parent_root_ids": [], **{name: made[name] for name in ("delta", "rule_region", "before_check", "after_check")}}
            ref, _ = fx.decision(request_id, "classification", data, [made["support"]])
            return {"decision": ref}

        # First root: four real proofs, published through the state CAS and replayed by a fresh process.
        first = proofs("OBL-A")
        outcome = fx.publish("record-correction-decision", classify("c1", "OBL-A", first))
        self.assertEqual(outcome["outcome"], "correction_decision_recorded")
        head_after_first = fx.knowledge()["correction_head"]
        self.assertEqual(fx.fresh_verify(), {"ok": True})
        rid_a = root_id("test.failure", "obligation", "OBL-A")
        self.assertEqual(outcome["correction"]["open_roots"], [rid_a])

        # Prerequisite control: the second root's diagnosis and every proof differ, so it separates.
        second = proofs("OBL-B")
        for name in ("delta", "rule_region", "before_check", "after_check"):
            self.assertNotEqual(second[name]["sha256"], first[name]["sha256"])

        # Same bytes under a new name never separate roots (content digest, not reference name).
        for name in ("delta", "rule_region", "before_check", "after_check"):
            renamed = fx.save(f"OBL-B-renamed-{name}.json", raw=(fx.root / first[name]["ref"]).read_bytes())
            self.assertEqual(renamed["sha256"], first[name]["sha256"])
            fx.refused("record-correction-decision", classify("rename-" + name, "OBL-B", {**second, name: renamed}),
                       text="shares causal evidence")
        # Each causal pointer that is absent, foreign to the workflow or digest-changed refuses publication.
        foreign_other = ".agents/orchestration/runtime/other-workflow-evidence/foreign.json"
        (fx.root / foreign_other).parent.mkdir(parents=True, exist_ok=True)
        (fx.root / foreign_other).write_bytes(b'{"foreign":true}\n')
        for name in ("delta", "rule_region", "before_check", "after_check"):
            absent = {"ref": fx.folder + f"never-written-{name}.json", "sha256": sha256(b"never written " + name.encode())}
            foreign = {"ref": foreign_other, "sha256": sha256(b'{"foreign":true}\n')}
            changed = {"ref": second[name]["ref"], "sha256": sha256(b"different bytes than the pinned file")}
            for label, bad in (("absent", absent), ("foreign", foreign), ("digest_changed", changed)):
                with self.subTest(pointer=name, variant=label):
                    fx.refused("record-correction-decision", classify(f"{label}-{name}", "OBL-B", {**second, name: bad}),
                               code="core_boundary_invalid" if label == "foreign" else "evidence_unusable")
                    self.assertEqual(fx.knowledge()["correction_head"], head_after_first)
        self.assertEqual(fx.fresh_verify(), {"ok": True})

        # Intact control: independent second root is recorded with a valid outer decision.
        independent = classify("c2", "OBL-B", second)
        outcome = fx.publish("record-correction-decision", independent)
        self.assertEqual(outcome["outcome"], "correction_decision_recorded")
        rid_b = root_id("test.failure", "obligation", "OBL-B")
        self.assertEqual(sorted(outcome["correction"]["open_roots"]), sorted([rid_a, rid_b]))
        self.assertEqual(fx.fresh_verify(), {"ok": True})
        before = fx.state_bytes()
        self.assertEqual(fx.publish("record-correction-decision", independent)["outcome"],
                         "correction_decision_already_recorded")
        self.assertEqual(fx.state_bytes(), before)

        # Retained replay: one missing or altered causal proof at a time invalidates the otherwise valid chain.
        events, _ = read_chain(fx.root, fx.workflow, fx.knowledge())
        self.assertEqual(len(events), 2)
        for owner, made in (("OBL-A", first), ("OBL-B", second)):
            for name in ("delta", "rule_region", "before_check", "after_check"):
                path = fx.root / made[name]["ref"]
                original = path.read_bytes()
                for label in ("missing", "altered"):
                    with self.subTest(replay=owner, pointer=name, variant=label):
                        try:
                            path.unlink() if label == "missing" else path.write_bytes(original + b" ")
                            replay = fx.fresh_verify()
                            self.assertFalse(replay["ok"], (owner, name, label))
                            self.assertEqual(replay["code"], "evidence_unusable", replay)
                            with self.assertRaises(CheckError):
                                read_chain_and_verify(fx)
                        finally:
                            path.write_bytes(original)
                        self.assertEqual(fx.fresh_verify(), {"ok": True})

    def test_rr1_vp003_cr003_accepted_s_predecessor_permits_one_exact_workflow_grant(self):
        """A real accepted correction that spent the last tightened workflow unit still accepts one exact grant."""
        from knowledge_runtime import correction_assessment
        from knowledge_retry_extension import read_extensions
        from knowledge_retry_policy import verified_state_view
        limit = {"max_recovery_dispatches_per_workflow": 1}
        key = "max_recovery_dispatches_per_workflow"
        fx = SLifecycle(self, "s_pre_open_testing", limit, corrected=True)
        k0 = fx.knowledge()
        records = closed(fx.root, fx.workflow, k0)
        # Prerequisite: the settled predecessor is the accepted PRE tester whose real child correction spent the unit.
        self.assertEqual(records[-1][1]["outcome"], "accepted")
        self.assertEqual([row["resolution"] is not None for rows in k0["correction_lineage"].values() for row in rows], [True])
        policy, view = fx.projection()
        self.assertEqual((view["workflow_spend"], policy["effective"][key]), (1, 1))
        self.assertEqual(view["stop_reasons"], ["workflow_exhausted"])
        slot = records[-1][0]["slot_id"]
        self.assertLess(view["slot_spend"][slot]["corrections"], policy["effective"]["max_delivery_corrections"])  # slot room
        before_assessment = correction_assessment(fx.root, fx.state())
        self.assertEqual(before_assessment["workflow"], {"spend": 1, "limit": 1, "remaining": 0})
        self.assertNotIn("record-correction-decision:continuation", before_assessment["options"])
        self.assertIn("extend-retry-budget", before_assessment["options"])
        row = {"scope": "workflow", "id": fx.workflow, "key": key, "old": 1, "increment": 1, "new": 2}

        # Controls: changed confirmation, an increase that does not block this action, a changed old limit: no effect.
        unconfirmed, _ = fx.grant("g-unconfirmed", [row], confirmed=False)
        fx.refused("extend-retry-budget", {"extension": unconfirmed}, text="confirmation")
        from knowledge_correction_lineage import slot_limits
        cap = slot_limits(policy, view["limits"], slot, records[-1][0]["role"])
        unneeded, _ = fx.grant("g-unneeded", [
            {"scope": "slot", "id": slot, "key": key_, "old": cap[key_], "increment": 1, "new": cap[key_] + 1}
            for key_ in ("max_delivery_corrections", "max_execution_attempts", "max_dispatches_per_slot")])
        fx.refused("extend-retry-budget", {"extension": unneeded}, text="does not block this action")
        wrong_old, _ = fx.grant("g-wrong-old", [{**row, "old": 2, "increment": 0, "new": 2}])
        fx.refused("extend-retry-budget", {"extension": wrong_old}, code="core_retry_extension_invalid")
        self.assertEqual(fx.knowledge().get("retry_extensions", []), [])

        # The exact grant publishes, reopens through the retained replay and leaves spend and pin untouched.
        grant_ref, receipt = fx.grant("g-exact", [row])
        self.assertEqual(receipt["stop_reasons"], ["workflow_exhausted"])
        self.assertEqual(fx.publish("extend-retry-budget", {"extension": grant_ref})["outcome"], "retry_budget_extended")
        state = fx.state()
        self.assertEqual(state["execution"]["project_knowledge"]["retry_extensions"], [grant_ref])
        self.assertEqual(read_extensions(fx.root, fx.workflow, state["execution"]["project_knowledge"])[0]["changes"], [row])
        verified_state_view(fx.root, state)
        self.assertEqual(fx.fresh_verify(), {"ok": True})
        policy2, view2 = fx.projection()
        self.assertEqual(policy2["effective"][key], 1)                                  # pin unchanged
        self.assertEqual((view2["workflow_spend"], view2["limits"]["workflow"]), (1, {key: 2}))
        after = correction_assessment(fx.root, state)
        self.assertEqual((after["workflow"], after["stop_reasons"]), ({"spend": 1, "limit": 2, "remaining": 1}, []))
        # Duplicate request is inert; a second grant of the now unexhausted total is refused.
        before = fx.state_bytes()
        self.assertEqual(fx.publish("extend-retry-budget", {"extension": grant_ref})["outcome"], "retry_budget_already_extended")
        self.assertEqual(fx.state_bytes(), before)
        again, _ = fx.grant("g-again", [{**row, "old": 2, "new": 3}])
        fx.refused("extend-retry-budget", {"extension": again}, text="verified blockers")

    VECTOR = {"max_root_rounds": 1, "root_checkpoint": 1, "max_delivery_corrections": 1, "max_task_retries": 1,
              "max_infrastructure_retries": 2, "max_no_start_recoveries": 1, "max_execution_attempts": 3,
              "max_dispatches_per_slot": 6}

    def test_rr1_vp007_cr007_root_and_slot_exhaustion_report_together_and_need_one_complete_vector(self):
        """Admission, status and the decision frame show root and slot stops together; partial grants never publish."""
        from knowledge_runtime import correction_assessment
        from knowledge_core import pointer
        fx = SLifecycle(self, "s_pre_close_pre_implement_testing", self.VECTOR, rooted=True)
        s_format_defect(fx)
        parent = pointer(fx.root, fx.workflow, fx.knowledge()["outstanding_boundary"])
        slot = parent["slot_id"]
        policy, view = fx.projection()
        rid = view["open_roots"][0]
        self.assertEqual((view["roots"][rid]["rounds"], view["roots"][rid]["cap"]), (0, 1))
        fx.child(roots=(rid,), expect="correction_failed")     # one real child: root round 1/1 and slot C 1/1 together
        policy, view = fx.projection()
        self.assertEqual((view["roots"][rid]["rounds"], view["slot_spend"][slot]["corrections"]), (1, 1))
        self.assertEqual(view["stop_reasons"], ["root_exhausted"])  # the root-level projection alone omits the slot

        # Status, decision frame and admission agree on the complete action-specific stop vector.
        both = ["root_exhausted", "slot_exhausted"]
        status = correction_assessment(fx.root, fx.state())
        self.assertEqual(status["stop_reasons"], both)
        self.assertEqual(fx.frame("probe-frame", "extend-retry-budget")["stop_reasons"], both)
        with self.assertRaises(CheckError) as stop:
            fx.child(roots=(rid,), settle=False)
        self.assertEqual(stop.exception.code, "correction_grant_required")
        self.assertIn("root_exhausted,slot_exhausted", str(stop.exception))
        # A hard stop cannot be acknowledged by a continuation.
        self.assertNotIn("record-correction-decision:continuation", status["options"])

        root_row = {"scope": "root", "id": rid, "key": "max_root_rounds", "old": 1, "increment": 1, "new": 2}
        def slot_row(key, old, new):
            return {"scope": "slot", "id": slot, "key": key, "old": old, "increment": new - old, "new": new}
        c_row, e_row, d_row = (slot_row("max_delivery_corrections", 1, 2), slot_row("max_execution_attempts", 3, 4),
                               slot_row("max_dispatches_per_slot", 6, 7))
        head = fx.knowledge().get("correction_head")
        # Partial or incoherent vectors refuse without any append (the displayed incomplete frame as well).
        incomplete, _ = fx.grant("g-incomplete-frame", [root_row], stop_reasons=["root_exhausted"])
        fx.refused("extend-retry-budget", {"extension": incomplete}, code="correction_frontier_stale")
        for label, rows, text in (("root only", [root_row], "blocked by: slot_exhausted"),
                                  ("slot without E and D", [root_row, c_row], "E and D headroom"),
                                  ("slot without D", [root_row, c_row, e_row], "E and D headroom"),
                                  ("slot only", [c_row, e_row, d_row], "blocked by: root_exhausted")):
            with self.subTest(partial=label):
                ref, receipt = fx.grant("g-" + label.replace(" ", "-"), rows)
                self.assertEqual(receipt["stop_reasons"], both)
                fx.refused("extend-retry-budget", {"extension": ref}, text=text)
                self.assertEqual(fx.knowledge().get("correction_head"), head)
                self.assertEqual(fx.knowledge().get("retry_extensions", []), [])

        # One complete approval clears both for exactly one further action; nothing unrelated widens.
        ref, receipt = fx.grant("g-complete", [root_row, c_row, e_row, d_row])
        before_complete = fx.state_bytes()
        try:
            outcome = fx.publish("extend-retry-budget", {"extension": ref})
        except CheckError as error:
            self.assertEqual(fx.state_bytes(), before_complete)
            self.fail("the one complete, exactly approved vector was refused: " + error.code + ": " + str(error))
        self.assertEqual(outcome["outcome"], "retry_budget_extended")
        policy, view = fx.projection()
        self.assertEqual(view["limits"], {"root": {rid: 2}, "workflow": {},
                                          "slot": {slot: {"max_delivery_corrections": 2, "max_execution_attempts": 4,
                                                          "max_dispatches_per_slot": 7}}})
        self.assertEqual(correction_assessment(fx.root, fx.state())["stop_reasons"], [])
        self.assertEqual(fx.fresh_verify(), {"ok": True})
        before = fx.state_bytes()
        self.assertEqual(fx.publish("extend-retry-budget", {"extension": ref})["outcome"], "retry_budget_already_extended")
        self.assertEqual(fx.state_bytes(), before)
        fx.child(roots=(rid,), expect="correction_failed")      # reopened admission agrees: exactly one more
        policy, view = fx.projection()
        self.assertEqual((view["roots"][rid]["rounds"], view["slot_spend"][slot]["corrections"], view["workflow_spend"]),
                         (2, 2, 2))
        self.assertEqual(correction_assessment(fx.root, fx.state())["stop_reasons"], both)
        with self.assertRaises(CheckError) as restop:
            fx.child(roots=(rid,), settle=False)
        self.assertEqual(restop.exception.code, "correction_grant_required")
        self.assertEqual(fx.fresh_verify(), {"ok": True})

    def test_rr1_vp006_cr006_s_redelivery_is_authorized_only_by_a_matching_sealed_child_and_charges_once(self):
        """Equivalent reformatting of an S seal needs its committed sealed correction; the child alone is charged."""
        from knowledge_core import pointer
        from knowledge_delivery_revision import chain
        from knowledge_retry_policy import verified_state_view
        fx = SLifecycle(self, "s_sealed_testing")
        state = fx.state()
        k0 = state["execution"]["project_knowledge"]
        block = state["execution"]["dispatch_return"]
        seal, report_ref = block["delivery_revision"], block["delivered_report"]["ref"]
        parent_active = k0["outstanding_boundary"]
        parent = pointer(fx.root, fx.workflow, parent_active)
        slot = parent["slot_id"]
        live = fx.root / report_ref
        original = live.read_bytes()
        self.assertEqual(sha256(original), block["delivered_report"]["sha256"])      # real seal of the real report
        self.assertEqual(len(chain(fx.root, fx.workflow, parent, seal)), 1)
        self.assertEqual(k0.get("correction_lineage", {}), {})

        def counts():
            """Correction fold and retry replay of the reopened state for the sealed tester's slot."""
            policy, view = fx.projection()
            slots = verified_state_view(fx.root, fx.state())["slots"][slot]
            return {"workflow": view["workflow_spend"], "corrections": view["slot_spend"][slot]["corrections"],
                    "reserved_dispatches": view["slot_spend"][slot]["dispatches"],
                    "executions": slots["executions"], "dispatches": slots["dispatches"], "reserved": slots["reserved"]}
        baseline = counts()
        def replay_revisions():
            """Legacy retry replay tallies published revisions only; a subset of the folded children, never summed."""
            return verified_state_view(fx.root, fx.state())["slots"][slot]["corrections"]

        # A mechanically equivalent reformat of the sealed report changes only whitespace.
        reformat = original + b" "
        live.write_bytes(reformat)
        request = {"report": {"ref": report_ref, "sha256": sha256(reformat)}, "supersedes": seal,
                   "correction_reason": "equivalent reformat"}
        fx.refused("redeliver", request, code="tester_delivery_revision_invalid", text="committed sealed correction")
        self.assertEqual(counts(), baseline)                    # no child, no revision, no charge

        # A failed sealed child is charged but authorizes nothing.
        from knowledge_result_lineage import matches
        rows = matches(fx.state(), parent["dispatch_id"])
        index_pin = rows[0]["candidate"] if rows else None     # an indexed delivery also binds its candidate
        failed = fx.child(mode="sealed", supersedes=seal, index_ptr=index_pin, edit=None, expect="correction_failed")
        after_failed = counts()
        self.assertEqual(after_failed["corrections"], baseline["corrections"] + 1)
        fx.refused("redeliver", request, code="tester_delivery_revision_invalid", text="corrected sealed correction")
        self.assertEqual(counts(), after_failed)

        # A corrected child authorizes exactly one successor, and only the bytes it selected.
        corrected = original + b"  "
        successor = {"ref": report_ref, "sha256": sha256(corrected)}
        child = fx.child(mode="sealed", supersedes=seal, index_ptr=index_pin, edit=corrected, successor=successor,
                         expect="corrected")
        self.assertEqual(child.resolution["successor"], successor)
        settled = counts()
        self.assertEqual(settled["corrections"], after_failed["corrections"] + 1)
        self.assertEqual(settled["workflow"], after_failed["workflow"] + 1)
        live.write_bytes(original + b"   ")                     # mismatched bytes: not the child's successor
        fx.refused("redeliver", {**request, "report": {"ref": report_ref, "sha256": sha256(original + b"   ")}},
                   code="tester_delivery_revision_invalid", text="successor differs")
        live.write_bytes(corrected)
        request = {**request, "report": successor}
        fx.refused("redeliver", {**request, "supersedes": {"ref": fx.folder + "x.json", "sha256": "2" * 64}},
                   code="tester_delivery_revision_invalid", text="Stale redelivery predecessor")
        self.assertEqual(counts(), settled)

        # The authorized successor publishes once; neither publication nor replay charges again.
        outcome = fx.publish("redeliver", request)
        self.assertEqual(outcome["outcome"], "delivery_revised")
        published = counts()
        self.assertEqual(published, settled)
        self.assertLessEqual(replay_revisions(), published["corrections"])
        revision = fx.state()["execution"]["dispatch_return"]["delivery_revision"]
        values = chain(fx.root, fx.workflow, parent, revision)
        self.assertEqual([v["revision"] for _, v, _ in values], [1, 2])
        self.assertEqual(values[0][0], seal)                                  # the original seal survives
        self.assertEqual(values[0][2], original)
        self.assertEqual((values[1][1]["correction_resolution"], values[1][1]["report"]), (child.resolution_ref, successor))
        before = fx.state_bytes()
        self.assertEqual(fx.publish("redeliver", request)["outcome"], "delivery_already_current")
        self.assertEqual(fx.state_bytes(), before)
        self.assertEqual(counts(), settled)
        self.assertEqual(fx.fresh_verify(), {"ok": True})
        # A retained revision whose settlement link is removed cannot stand beside its valid predecessor.
        unlinked = {name: value for name, value in json.loads((fx.root / revision["ref"]).read_text("utf-8")).items()
                    if name != "correction_resolution"}
        with self.assertRaisesRegex(CheckError, "Invalid mechanical delivery supersession"):
            chain(fx.root, fx.workflow, parent, fx.save("unlinked-revision.json", unlinked))

    def test_rr1_vp004_cr004_sealed_successor_resolves_from_retained_snapshot_after_canonical_path_reuse(self):
        """A later tester cycle reusing the canonical report path cannot change what the older selection resolved."""
        import knowledge_return_correction as correction
        fx = SLifecycle(self, "s_sealed_testing")
        done = fx.sealed_successor()
        k = fx.knowledge()
        lineage = k["correction_lineage"][done.parent["dispatch_id"]]
        resolution = correction.pointer(fx.root, fx.workflow, lineage[-1]["resolution"])
        snapshot = resolution["attempt_snapshots"][0]["snapshot"]
        canonical = fx.root / done.report_ref
        self.assertEqual(canonical.read_bytes(), done.corrected)
        self.assertEqual((fx.root / snapshot["ref"]).read_bytes(), done.corrected)
        self.assertEqual(snapshot["sha256"], done.successor["sha256"])
        # Intact control: the live selection verifies at the current seal and historically.
        for historical in (False, True):
            self.assertEqual(correction.verify_lineage(fx.root, fx.workflow, lineage, done.active,
                                                       historical=historical, k=k), lineage)
        self.assertEqual(fx.fresh_verify(historical=True), {"ok": True})
        current = correction.select_s_successor(fx.root, fx.state(), lineage[-1]["resolution"])
        self.assertEqual(current["selected_digest"], done.successor["sha256"])

        # A later legitimate tester cycle writes different bytes to the same canonical path.
        later = done.corrected + b'\n'
        canonical.write_bytes(later)
        self.assertNotEqual(sha256(later), done.successor["sha256"])
        selected = correction.successor_selection(fx.root, fx.workflow, correction.pointer(fx.root, fx.workflow, lineage[-1]["boundary"]),
                                                  resolution, historical=True)
        self.assertEqual((selected["successor"], selected["selected_digest"]), (done.successor, done.successor["sha256"]))
        self.assertEqual(correction.verify_lineage(fx.root, fx.workflow, lineage, done.active, historical=True, k=k), lineage)
        self.assertEqual(fx.fresh_verify(historical=True), {"ok": True})
        # The current selection is different: live canonical bytes must still equal what it selected.
        with self.assertRaises(CheckError):
            correction.select_s_successor(fx.root, fx.state(), lineage[-1]["resolution"])
        with self.assertRaises(CheckError):
            correction.tester_corrected_selection(fx.root, fx.state(), done.successor)
        correction.corrected_selection(fx.root, fx.workflow, lineage, done.active, [done.successor], historical=True, k=k)
        canonical.write_bytes(done.corrected)                                  # restored: the live selection verifies
        correction.tester_corrected_selection(fx.root, fx.state(), done.successor)
        canonical.write_bytes(later)

        # Missing, swapped or altered old snapshot refuse historically, even when canonical bytes match again.
        snap_path = fx.root / snapshot["ref"]
        retained = snap_path.read_bytes()
        for label, change in (("missing", lambda: snap_path.unlink()),
                              ("altered", lambda: snap_path.write_bytes(retained + b" ")),
                              ("swapped", lambda: snap_path.write_bytes(done.original))):
            for canonical_bytes_ in (later, done.corrected):
                with self.subTest(snapshot=label, canonical_matches=canonical_bytes_ == done.corrected):
                    canonical.write_bytes(canonical_bytes_)
                    try:
                        change()
                        with self.assertRaises(CheckError):
                            correction.verify_lineage(fx.root, fx.workflow, lineage, done.active, historical=True, k=k)
                    finally:
                        snap_path.write_bytes(retained)
            self.assertEqual(correction.verify_lineage(fx.root, fx.workflow, lineage, done.active,
                                                       historical=True, k=k), lineage)

    def test_rr1_vp009_s_correction_veto_releases_only_the_execution_reservation(self):
        """A proved no-start child keeps its dispatch, slot, root and workflow spend and releases only E (child level)."""
        from knowledge_core import pointer
        fx = SLifecycle(self, "s_pre_close_pre_implement_testing", {}, rooted=True)
        s_format_defect(fx)
        parent = pointer(fx.root, fx.workflow, fx.knowledge()["outstanding_boundary"])
        slot = parent["slot_id"]
        policy, view = fx.projection()
        rid = view["open_roots"][0]
        before = {"workflow": view["workflow_spend"], "slot": dict(view["slot_spend"][slot]), "root": view["root_spend"][rid]}
        workspace = fx.state_bytes()
        child = fx.child(roots=(rid,), veto=True, expect="correction_not_started")
        policy, after_view = fx.projection()
        spent = after_view["slot_spend"][slot]
        # Original charges stay: one workflow total, one root round, one slot correction and one dispatch.
        self.assertEqual(after_view["workflow_spend"], before["workflow"] + 1)
        self.assertEqual(after_view["root_spend"][rid], before["root"] + 1)
        self.assertEqual(spent["corrections"], before["slot"]["corrections"] + 1)
        self.assertEqual(spent["dispatches"], before["slot"]["dispatches"] + 1)
        # Only the execution reservation is released: no execution counted, nothing left reserved for the child.
        self.assertEqual(spent["executions"], before["slot"]["executions"])
        self.assertEqual(spent["reserved"], before["slot"]["reserved"])
        self.assertEqual(child.resolution["delta"], [])                       # unchanged workspace
        self.assertEqual(child.resolution["outcome"], "correction_not_started")
        self.assertEqual(fx.fresh_verify(), {"ok": True})

    def test_rr1_vp009_replacement_leg_targeted_dispatch_no_start_is_replaced_by_one_n_without_a_new_correction(self):
        """Dispatch level: a vetoed targeted corrective dispatch keeps D, total, slot C and root round; its N adds one total only."""
        def genesis(root):
            fx = SLifecycle(self, root=root)
            fx.publish("record-correction-decision", {"decision": fx.classify_independent("root-genesis", "FORMAT-R")})
        with s_writer_enabled():
            outcome = self.run_stages(lifecycle=True, active_v6=True, s_profile=True, s_limits={},
                                      s_prelude=genesis, s_replace=True)
        self.assertEqual(outcome, "s_replaced")

    def test_rr1_vp005_cr005_failed_post_debt_needs_exact_ordered_state_and_report_parity(self):
        """Real S lifecycle: a failed POST with two shortfalls, two recorded defers, review, completion and replay."""
        with s_writer_enabled():
            self.run_stages(lifecycle=True, active_v6=True, s_profile=True, s_limits={}, s_deferral=True)

    def test_bind_takeover_s_idle_writer_claim_shapes_refuse_without_mutation(self):
        from knowledge_recovery import s_idle_evidence
        from test_knowledge_operator_recovery import checkout_inventory
        fx = SLifecycle(self, "s_pre_open_testing")
        state = fx.state()
        child = "unmatched-idle-writer"
        name = "core-writer-" + sha256(child.encode()) + ".json"
        for label, claim in (
                ("unhashable digest", {"ref": fx.folder + "orphan-claim.json", "sha256": ["not-a-string"]}),
                ("orphan digest", {"ref": fx.folder + "orphan-claim.json", "sha256": "f"*64}),
                ("non-object claim", ["not-a-dict"])):
            with self.subTest(reservation=label):
                reservation = fx.save(name, {
                    "contract": "knowledge-core-delegated-writer/v1", "workflow_id": fx.workflow,
                    "parent_id": "closed-parent", "child_id": child, "parent_tool_call_id": "nested",
                    "claim": claim, "allowed_paths": ["src/refund/new.py"]})
                before = checkout_inventory(fx.root)
                try:
                    with self.assertRaisesRegex(CheckError, "Unterminated reservation or unmatched writer terminal"):
                        s_idle_evidence(fx.root, state)
                finally:
                    after = checkout_inventory(fx.root)
                    (fx.root / reservation["ref"]).unlink(missing_ok=True)
                    self.assertEqual(after, before)

    def test_bind_takeover_idle_late_history_preserves_prior_evidence(self):
        from test_knowledge_operator_recovery import BoundWorkflow, registered_bind, current_binding, BINDING
        w = BoundWorkflow(self, history=True)
        prior = {p.name: p.read_bytes() for p in (w.root / w.folder).iterdir()}
        binding = w.raw(BINDING)
        result = registered_bind(self, w)
        self.assertFalse(result["result"].get("isError"), result)
        self.assertEqual(len(result["prompts"]), 1)
        self.assertEqual(w.load()["history"], [{"sequence": 1}])
        self.assertEqual(w.raw(BINDING), binding)
        for name, raw in prior.items():
            self.assertEqual((w.root / w.folder / name).read_bytes(), raw)
        self.assertEqual(current_binding(w.root, w.workflow)["session_sha256"], w.new_owner)

    def test_bind_takeover_real_epochless_history_late_pin_replays(self):
        from test_knowledge_operator_recovery import registered_bind, session_digest
        from knowledge_lifecycle import current_binding, binding_ref
        fx = SLifecycle(self, "s_pre_open_testing")
        state = fx.state()
        before = fx.state_bytes()
        prior = {p.relative_to(fx.root).as_posix(): p.read_bytes()
                 for p in (fx.root / fx.folder).iterdir() if p.is_file()}
        original_binding = (fx.root / binding_ref(fx.root, fx.workflow)).read_bytes()
        fx.new_session = fx.root.parent / (fx.root.name + "-next-main.jsonl")
        fx.new_session.write_bytes(b"{}\n")
        self.addCleanup(fx.new_session.unlink, missing_ok=True)
        result = registered_bind(self, fx)
        self.assertFalse(result["result"].get("isError"), result)
        self.assertEqual(len(result["prompts"]), 1)
        self.assertEqual(fx.state()["history"], state["history"])
        self.assertEqual(fx.knowledge()["boundary_history"], state["execution"]["project_knowledge"]["boundary_history"])
        self.assertNotEqual(fx.state_bytes(), before)
        self.assertEqual((fx.root / binding_ref(fx.root, fx.workflow)).read_bytes(), original_binding)
        for ref, raw in prior.items():
            self.assertEqual((fx.root / ref).read_bytes(), raw)
        self.assertEqual(current_binding(fx.root, fx.workflow)["session_sha256"], session_digest(fx.new_session))
        from knowledge_core import closed
        self.assertEqual(len(closed(fx.root, fx.workflow, fx.knowledge())), len(state["execution"]["project_knowledge"]["boundary_history"]))

    def test_bind_takeover_second_owner_chain_replays_and_historical_corruption_refuses(self):
        from test_knowledge_operator_recovery import registered_bind, session_digest
        from knowledge_lifecycle import current_binding, binding_ref
        from knowledge_core import closed
        from knowledge_owner_recovery import verify_historical_owner_epochs
        fx = SLifecycle(self, "s_pre_open_testing")
        original = fx.state()
        fx.new_session = fx.root.parent / (fx.root.name + "-second-owner.jsonl")
        third = fx.root.parent / (fx.root.name + "-third-owner.jsonl")
        for session in (fx.new_session, third):
            session.write_bytes(b"{}\n")
            self.addCleanup(session.unlink, missing_ok=True)
        for session in (fx.new_session, third):
            result = registered_bind(self, fx, session=session)
            self.assertFalse(result["result"].get("isError"), result)
            self.assertEqual(len(result["prompts"]), 1)
        k = fx.knowledge()
        self.assertEqual(len(k["owner_transfers"]), 2)
        self.assertEqual(current_binding(fx.root, fx.workflow)["session_sha256"], session_digest(third))
        self.assertEqual(k["boundary_history"], original["execution"]["project_knowledge"]["boundary_history"])
        records = closed(fx.root, fx.workflow, k, historical=True)
        self.assertEqual(len(records), len(k["boundary_history"]))
        verify_historical_owner_epochs(fx.root, fx.state(), records)
        latest = fx.root / k["owner_transfers"][-1]["ref"]
        raw = latest.read_bytes()
        for field, value in (("previous_transfer", {"ref": "foreign", "sha256": "0"*64}),
                             ("lease", {"ref": "foreign", "sha256": "0"*64})):
            with self.subTest(corruption=field):
                broken = json.loads(raw)
                broken[field] = value
                broken_raw = canonical_bytes(broken)
                latest.write_bytes(broken_raw)
                altered = copy.deepcopy(k)
                altered["owner_transfers"][-1]["sha256"] = sha256(broken_raw)
                try:
                    altered_state = fx.state()
                    altered_state["execution"]["project_knowledge"] = altered
                    with self.assertRaises((CheckError, ValueError)):
                        verified = closed(fx.root, fx.workflow, altered, historical=True)
                        verify_historical_owner_epochs(fx.root, altered_state, verified)
                finally:
                    latest.write_bytes(raw)
        resolution = json.loads((fx.root / k["boundary_history"][0]["ref"]).read_bytes())
        historical_boundary = fx.root / resolution["boundary"]["ref"]
        saved = historical_boundary.read_bytes()
        try:
            altered = json.loads(saved)
            altered["owner_epoch"] = 2
            historical_boundary.write_bytes(canonical_bytes(altered))
            with self.assertRaises((CheckError, ValueError)):
                closed(fx.root, fx.workflow, k, historical=True)
        finally:
            historical_boundary.write_bytes(saved)
        binding = fx.root / binding_ref(fx.root, fx.workflow)
        saved = binding.read_bytes()
        try:
            altered = json.loads(saved)
            altered["session_sha256"] = "f"*64
            binding.write_bytes(canonical_bytes(altered))
            with self.assertRaises((CheckError, ValueError)):
                current_binding(fx.root, fx.workflow)
        finally:
            binding.write_bytes(saved)
        self.assertEqual(current_binding(fx.root, fx.workflow)["session_sha256"], session_digest(third))

    def test_bind_takeover_interrupted_mutation_keeps_observed_tree(self):
        from test_knowledge_operator_recovery import registered_bind, session_digest
        fx = SLifecycle(self, "s_sealed_testing")
        state = fx.state()
        k = state["execution"]["project_knowledge"]
        active = k["outstanding_boundary"]
        boundary = json.loads((fx.root / active["ref"]).read_bytes())
        # Retain the real sealed S tester boundary and earlier PRE evidence, but no indexed return.
        state["metadata"]["raw_context"]["agent_outputs"] = [
            row for row in state["metadata"]["raw_context"]["agent_outputs"]
            if row.get("dispatch_id") != boundary["dispatch_id"]]
        (fx.root / fx.state_ref).write_bytes(canonical_bytes(state))
        fx.new_session = fx.root.parent / (fx.root.name + "-new-main.jsonl")
        fx.new_session.write_bytes(b"{}\n")
        self.addCleanup(fx.new_session.unlink, missing_ok=True)
        report = fx.root / state["artifacts"]["test_report"]
        before_report = report.read_bytes()
        pre_report = fx.root / state["artifacts"]["pre_test_report"]
        before_pre = pre_report.read_bytes()
        dirty = fx.root / "tests/test_refund.py"
        dirty.write_bytes(dirty.read_bytes() + b"\n# unfinished changes remain\n")
        dirty_bytes = dirty.read_bytes()
        before_history = list(k["boundary_history"])
        result = registered_bind(self, fx)
        self.assertFalse(result["result"].get("isError"), result)
        self.assertEqual(dirty.read_bytes(), dirty_bytes)
        self.assertEqual(report.read_bytes(), before_report)
        self.assertEqual(pre_report.read_bytes(), before_pre)
        after = fx.knowledge()
        self.assertNotIn("outstanding_boundary", after)
        self.assertNotIn("dispatch_claim", after)
        self.assertEqual(after["boundary_history"][:-1], before_history)
        resolution = json.loads((fx.root / after["boundary_history"][-1]["ref"]).read_bytes())
        self.assertEqual(resolution["outcome"], "interrupted")
        self.assertIn("takeover_cessation", resolution)
        self.assertIsNone(resolution["receipt"])
        self.assertIsNone(resolution["acceptance"])
        self.assertIn("partial_mutation", resolution)
        from knowledge_lifecycle import current_binding
        self.assertEqual(current_binding(fx.root, fx.workflow)["session_sha256"], session_digest(fx.new_session))
        from knowledge_core import closed
        _, entry = closed(fx.root, fx.workflow, after)[-1]
        self.assertEqual(entry["outcome"], "interrupted")
        records = closed(fx.root, fx.workflow, after)
        self.assertFalse(any(b["state"] == "TESTING" and e["outcome"] == "accepted" for b, e in records))
        from knowledge_core import require_open_tester
        with self.assertRaisesRegex(CheckError, "live opened phase"):
            require_open_tester(fx.root, fx.state(), records)
        with s_writer_enabled():
            opened = subprocess.run([sys.executable, str(REPO_ROOT / ".agents/scripts/tester_stage.py"),
                "open", "--root", str(fx.root), "--workflow-id", fx.workflow, "--case-id", "VP-001",
                "--requirement-id", "REQ-001", "--testing-source-state", state["testing"]["source_state"],
                "--report", state["artifacts"]["implementation_report"]],
                capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(opened.returncode, 0, opened.stdout + opened.stderr)
        fresh_state = fx.state()
        token = fresh_state["execution"]["dispatch_return"]["cycle_token"]
        self.assertNotEqual(token, json.loads(before_report)["cycle_token"])
        from knowledge_stage_evidence import validate_tester_delivery
        with self.assertRaisesRegex(CheckError, "cycle token"):
            validate_tester_delivery(fx.root, fresh_state, before_report)
        with self.assertRaises(CheckError):
            validate_tester_delivery(fx.root, fresh_state, before_pre)
        fresh = json.loads(before_report)
        fresh["cycle_token"] = token
        evidence = fx.save("takeover-fresh-check.json", {"cycle_token": token,
            "observed_verification_sha256": sha256(dirty.read_bytes()), "result": "fixture passed"})
        for row in fresh["case_results"]:
            row.update(evidence_mode="executed", evidence_refs=[evidence["ref"]])
        dependencies = validate_tester_delivery(fx.root, fresh_state, canonical_bytes(fresh))
        self.assertEqual(dependencies["report_evidence"], [evidence])
        self.assertEqual(dirty.read_bytes(), dirty_bytes)

    def test_bind_takeover_started_mutation_keeps_delta_cleans_markers_and_prepares_current_tree(self):
        self.run_stages(lifecycle=True, preparation=True, owner_recovery="bind_takeover", active_v6=True, local_operator=True)

    def test_bind_takeover_process_loss_after_cas_rebind_cleans_and_selects_once(self):
        self.run_stages(lifecycle=True, preparation=True, owner_recovery="bind_takeover_crash", active_v6=True, local_operator=True)

    def test_bind_takeover_foreign_marker_after_cas_is_never_deleted(self):
        self.run_stages(lifecycle=True, preparation=True, owner_recovery="bind_takeover_replace", active_v6=True, local_operator=True)

    def test_bind_takeover_interrupted_cleanup_lock_is_recovered_by_next_rebind(self):
        self.run_stages(lifecycle=True, preparation=True, owner_recovery="bind_takeover_resume_crash",
                        active_v6=True, local_operator=True)

    def test_bind_takeover_epoch_order_uses_valid_retained_records(self):
        self.run_stages(lifecycle=True, preparation=True, owner_recovery="bind_takeover_epoch_order",
                        active_v6=True, local_operator=True)

    def test_bind_takeover_signed_legacy_lease_hash_validation(self):
        self.run_stages(lifecycle=True, preparation=True, owner_recovery="started",
                        active_v6=True, legacy_signed_lease=True)

    def test_bind_takeover_add_change_remove_preserves_exact_current_tree(self):
        self.run_stages(lifecycle=True, preparation=True, owner_recovery="bind_takeover_matrix", active_v6=True, local_operator=True)

    def test_bind_takeover_unclaimed_review_and_conflict_matrix(self):
        from test_knowledge_operator_recovery import registered_bind, checkout_inventory
        from knowledge_core import closed
        for scenario in ("unclaimed", "review", "indexed_return", "changed_head"):
            with self.subTest(scenario=scenario):
                if scenario == "review":
                    root = Path(tempfile.mkdtemp(prefix="takeover-review-"))
                    self.addCleanup(remove_git_dir, root)
                    shutil.copytree(core_lifecycle_captures()["armed_code_review"], root, dirs_exist_ok=True)
                    binding = root / ".agents/orchestration/runtime/.knowledge-core-session-binding.json"
                    original = json.loads(binding.read_bytes())
                    original["workspace"] = str(root.resolve())
                    binding.write_bytes(canonical_bytes(original))
                    fx = SLifecycle(self, root=root)
                else:
                    fx = SLifecycle(self, "s_armed_implementation")
                state = fx.state()
                k = state["execution"]["project_knowledge"]
                active = k.get("outstanding_boundary") or k["expected_review"]
                boundary = json.loads((fx.root / active["ref"]).read_bytes())
                self.assertNotIn("dispatch_claim", k)
                fx.new_session = fx.root.parent / (fx.root.name + "-takeover-main.jsonl")
                fx.new_session.write_bytes(b"{}\n")
                self.addCleanup(fx.new_session.unlink, missing_ok=True)
                if scenario == "indexed_return":
                    state["metadata"]["raw_context"]["agent_outputs"].append(
                        {"dispatch_id": boundary["dispatch_id"]})
                    (fx.root / fx.state_ref).write_bytes(canonical_bytes(state))
                elif scenario == "changed_head":
                    subprocess.run(["git", "commit", "--allow-empty", "-qm", "fixture changed HEAD"],
                                   cwd=fx.root, check=True, capture_output=True)
                before = checkout_inventory(fx.root)
                result = registered_bind(self, fx)
                if scenario in ("indexed_return", "changed_head"):
                    self.assertTrue(result["result"].get("isError"), result)
                    self.assertEqual(result["prompts"], [])
                    self.assertRegex(result["result"]["content"][0]["text"],
                                     "Indexed ordinary return" if scenario == "indexed_return" else "Git HEAD changed")
                    self.assertEqual(checkout_inventory(fx.root), before)
                else:
                    self.assertFalse(result["result"].get("isError"), result)
                    self.assertEqual(len(result["prompts"]), 1)
                    _, entry = closed(fx.root, fx.workflow, fx.knowledge())[-1]
                    self.assertEqual(entry["outcome"], "interrupted")
                    self.assertIsNone(entry["claim"])
                    self.assertIsNone(entry["acceptance"])
                    self.assertNotIn("partial_mutation", entry)

    def test_shared_checkout_detached_advisor_settlement_ignores_checkout_controls_not_live_controls(self):
        captures = core_lifecycle_captures()
        root = Path(tempfile.mkdtemp(prefix="advisor-settlement-"))
        self.addCleanup(remove_git_dir, root)
        shutil.copytree(captures["terminal_completed"], root, dirs_exist_ok=True)
        shutil.copytree(REPO_ROOT / ".agents/scripts", root / ".agents/scripts",
                        ignore=shutil.ignore_patterns("__pycache__"), dirs_exist_ok=True)
        session = root.parent / (root.name + "-main.jsonl")
        session.write_bytes(b"{}\n")
        self.addCleanup(session.unlink, missing_ok=True)
        script = r"""
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import cp from 'node:child_process';
const [root,session,module,workflow]=process.argv.slice(1);
const {publishSelection,detachedHolds}=await import(module);
const validation=cp.spawnSync('python',['.agents/scripts/validate_runtime_state.py','--state',
  '.agents/orchestration/runtime/'+workflow+'.json'],{cwd:root,encoding:'utf8'});
assert.equal(validation.status,0,validation.stdout+validation.stderr);
publishSelection(root,session,workflow,'detach',[{side:'advisor',identity:'a'.repeat(64)}],null);
const runtime=path.join(root,'.agents/orchestration/runtime');
assert.deepEqual(detachedHolds(root),[]);
const files=['.knowledge-core-worktree-occupant.json','.knowledge-core-worktree-lease.json'];
for(const name of files) fs.writeFileSync(path.join(runtime,name),'malformed legacy bytes');
assert.deepEqual(detachedHolds(root),[]);
for(const name of [workflow+'-bootstrap.lock',workflow+'-core-update.lock',
                  workflow+'-evidence/core-parent-live.json',workflow+'-evidence/core-delegated-writer-live.json']) {
  const file=path.join(runtime,name);
  fs.writeFileSync(file,'retained live control');
  assert.deepEqual(detachedHolds(root),[workflow],name);
  assert.equal(fs.readFileSync(file,'utf8'),'retained live control');
  fs.unlinkSync(file);
  assert.deepEqual(detachedHolds(root),[]);
}
for(const name of files) assert.equal(fs.readFileSync(path.join(runtime,name),'utf8'),'malformed legacy bytes');
console.log('advisor settlement and four independent live-control refusals passed');
"""
        result = subprocess.run(["node", "--input-type=module", "-e", script, str(root), str(session),
            (REPO_ROOT / ".agents/scripts/advisor-session.mjs").as_uri(), WORKFLOW_ID],
            text=True, capture_output=True, encoding="utf-8", timeout=120)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_external_owner_retirement_partial_mutation_and_crash_cleanup(self):
        self.run_stages(lifecycle=True,preparation=True,owner_recovery="started",active_v6=True)

    def test_external_unknown_execution_and_idle_owner_transfer(self):
        self.run_stages(lifecycle=True,preparation=True,owner_recovery="unknown",active_v6=True)

    def test_vp007_harness_plan_check_requires_pinned_schedule_before_pre(self):
        self.check_pending_plan_reservation(harness=True)

    def test_w02_default_plan_check_requires_pinned_schedule_before_pre(self):
        self.check_pending_plan_reservation(harness=False)

    def test_w04d_logical_schedule_plan_check_is_non_authorizing(self):
        self.check_pending_plan_reservation(harness=False, logical=True)

    def test_w04_unsupported_shared_staged_plan_rejected_before_approval(self):
        for mode in ("shared","post_shared_doc"):
            with self.subTest(mode=mode):
                self.check_pending_plan_reservation(harness=False, logical=True, unsupported=mode)

    def test_w04_unsupported_profiled_units_rejected_before_approval(self):
        self.check_pending_plan_reservation(harness=True, logical=True, unsupported="profile")

    def check_pending_plan_reservation(self,*,harness,logical=False,unsupported=None):
        import knowledge_worktree as worktree
        from test_check_knowledge_targets import INDEX, DOCS, REFUND, fence
        ws = Workspace(self, index=False)
        main = ws.root
        with (main / ".git/info/exclude").open("a", encoding="utf-8") as handle:
            handle.write("\n.agents/orchestration/runtime/\n")
        root = ws.outside / "linked"
        subprocess.run(["git", "worktree", "add", "--detach", str(root)], cwd=main,
                       check=True, capture_output=True)
        ws.root = root
        workflow = WORKFLOW_ID
        folder = f".agents/orchestration/runtime/{workflow}-evidence/"
        state_ref = f".agents/orchestration/runtime/{workflow}.json"
        def save(ref, value):
            raw = canonical_bytes(value)
            ws.write(ref, raw.decode("utf-8"))
            return {"ref": ref, "sha256": sha256(raw)}
        plan = ".agents/plans/b07/implementation.md"
        verification_plan = ".agents/plans/b07/verification.md"
        source = "src/refund/new.py"
        verification = "tests/test_refund.py"
        doc = DOCS[REFUND]
        planned = [source, verification, INDEX, doc]
        ws.write(verification_plan, "# Verification plan\n\nVP-001 fixture acceptance.\n")
        ws.write(plan, "# fixture change\nREQ-001 VP-001 TASK-001\n" + fence(
            "knowledge_bootstrap: true\nknowledge_targets:\n"
            f"  - capability: {REFUND}\n    doc: {doc}\n"
            "    operation: create\n    capture_class: new_capability\n    tasks: [TASK-001]\n"
            "knowledge_registry_changes:\n"
            f"  - capability: {REFUND}\n    doc: {doc}\n"
            f"    operation: register\n    sources: [src/refund/**, {verification}]\n    tasks: [TASK-001]\n"))
        if logical:
            ws.write(plan,(root/plan).read_text(encoding="utf-8")+"\n"+fence(
                "execution_units:\n"
                "  - unit_id: TASK-001\n    state: IMPLEMENTATION\n    role: implementer\n"
                "    required: true\n    dependencies: []\n    change_ids: [CHG-001]\n"
                f"    paths: [{source}, {INDEX}, {doc}]\n"))
        if unsupported in ("shared","post_shared_doc"):
            original=(root/plan).read_text(encoding="utf-8")
            # Overlap a knowledge target: the designated writer must remain
            # its exclusive owner even when production handover is supported.
            raw=original.rsplit("\x60\x60\x60yaml",1)
            self.assertEqual(len(raw),2)
            ws.write(plan,raw[0]+fence(
                "execution_units:\n"
                "  - unit_id: TASK-001\n    state: IMPLEMENTATION\n    role: implementer\n"
                "    required: true\n    dependencies: []\n    change_ids: [CHG-001]\n"
                + (f"    paths: [{source}, {INDEX}, {doc}]\n" if unsupported=="post_shared_doc"
                   else f"    paths: [{source}, {doc}]\n")
                + "  - unit_id: TASK-002\n    state: IMPLEMENTATION\n    role: implementer\n"
                  "    required: true\n    dependencies: [TASK-001]\n    change_ids: [CHG-002]\n"
                + (f"    paths: [{source}, {doc}]\n" if unsupported=="post_shared_doc"
                   else f"    paths: [{source}, {INDEX}, {doc}]\n")
                + f"    handover_paths: [{source}, {doc}]\n"))
        subprocess.run(["git", "add", "-f", "--", plan], cwd=root, check=True, capture_output=True)
        ws.commit("fixture plan")
        status = {}
        status_preview(root, argparse.Namespace(policy_snapshot=None), status)
        policy = save(folder+"knowledge-policy.json", status["policy_snapshot"])
        identity = save(folder + "core-worktree-identity.json", {"legacy": True})
        state = {"workflow_id": workflow, "workflow_name": "wf_feature_development",
                 "workflow_definition_version": 6, "current_state": "PLAN_REVIEW",
                 "artifacts": {"implementation_plan": plan,
                               "verification_plan": verification_plan},
                 "approval": {"status": "approved", "knowledge_approval_ref": "fixture-approval",
                              "approved_scope": [source, INDEX, doc], "approved_verification_scope": [verification]},
                 "execution": {"project_knowledge": fragment(policy, profile="knowledge-core/harness-v1", worktree_identity=identity)
                               if harness else fragment(policy)}}
        before = save(state_ref, state)
        def check(staging):
            scope = save(folder+("scheduled" if staging else "unscheduled")+"-scope.json",
                make_scope_check(root, workflow, plan, policy["sha256"], planned,
                                 state["artifacts"], [plan], staging))
            req = save(folder+"plan-request.json", {"scope_check": scope})
            p = subprocess.run([sys.executable, str(REPO_ROOT/".agents/scripts/knowledge_runtime.py"),
                "--root", str(root), "--state", state_ref, "--phase", "activation-plan",
                "--core-request", req["ref"]], capture_output=True, text=True, encoding="utf-8", timeout=30)
            self.assertEqual(sha256((root/state_ref).read_bytes()), before["sha256"])
            return p.returncode, json.loads(p.stdout)
        if logical:
            from knowledge_staging_schedule import UNIT_SCHEDULE_CONTRACT, UNIT_DEADLINE
            from check_knowledge_targets import read_staging_schedule
            schedule={"contract":UNIT_SCHEDULE_CONTRACT,"writer_unit_id":"TASK-001",
                      "allowed_before_writer_units":[],
                      "allowed_before_writer_checkpoints":["PRE_IMPLEMENT_TESTING"],
                      "must_reconcile_by":UNIT_DEADLINE}
            if unsupported=="shared":
                schedule.update(writer_unit_id="TASK-002",allowed_before_writer_units=["TASK-001"])
            ref=save(folder+"logical-staging.json",schedule)["ref"]
            code,result=check(ref)
            if unsupported:
                self.assertNotEqual(code,0,result)
                self.assertEqual(result["outcome"],"failed")
                self.assertIn("unit_staging_not_enabled",[f["code"] for f in result["findings"]])
                self.assertFalse(result["transition_authorized"])
                self.assertEqual((root/state_ref).read_bytes(),canonical_bytes(state))
                return
            self.assertEqual(code,0,result)
            self.assertEqual(result["outcome"],"passed")
            self.assertEqual(result["findings"],[])
            self.assertFalse(result["unit_staging_candidate"]["activation_authorized"])
            self.assertEqual(result["unit_staging_candidate"]["required_writer_paths"],sorted([INDEX,doc]))
            self.assertFalse(result["transition_authorized"])
            with self.assertRaises(CheckError):
                read_staging_schedule(root,ref)
            wrong=save(folder+"wrong-logical-staging.json",{**schedule,"writer_unit_id":"TASK-999"})["ref"]
            code,result=check(wrong)
            self.assertNotEqual(code,0,result)
            self.assertIn("unit_staging_invalid",[f["code"] for f in result["findings"]])
            self.assertNotIn("unit_staging_candidate",result)
            return
        code, result = check(None)
        self.assertNotEqual(code, 0, result)
        self.assertIn("staging_schedule_required", [f["code"] for f in result["findings"]])
        self.assertEqual(result["operation_outcome"]["consequence"],"required")
        self.assertEqual(result["operation_outcome"]["failure_boundary"],"validation")
        self.assertEqual(result["operation_outcome"]["publication_outcome"],"not_required")
        self.assertFalse(result["operation_outcome"]["retry_safe"])
        self.assertFalse(result["transition_authorized"])
        empty=save(folder+"empty-staging.json",{"writer_dispatch_id":"implementation-1-1",
            "before_writer_dispatch_ids":[]})["ref"]
        code,result=check(empty)
        self.assertNotEqual(code,0,result)
        self.assertIn("staging_schedule_required",[f["code"] for f in result["findings"]])
        staging = save(folder+"staging.json", {"writer_dispatch_id": "implementation-1-1",
            "before_writer_dispatch_ids": ["pre_implement_testing-1-1"]})["ref"]
        code, result = check(staging)
        self.assertEqual(code, 0, result)
        self.assertEqual(result["outcome"], "passed")
        self.assertFalse(result["transition_authorized"])

    def test_w04d_logical_writer_failed_result_retries_and_completes(self):
        for mode in (True,"shared","post_shared","skip_frontier"):
            with self.subTest(logical_staging=mode):
                self.run_stages(lifecycle=True,active_v6=True,capture="greenfield",logical_staging=mode)

    def test_w06_same_side_logical_handover_and_aggregate_replay(self):
        self.run_stages(lifecycle=True,active_v6=True,capture="greenfield",logical_staging="same_side")

    def test_w06_cancel_accepted_pending_logical_pre(self):
        self.run_stages(lifecycle=True,active_v6=True,capture="greenfield",
                        logical_staging=True,idle_cancel_stage="PRE_IMPLEMENT_TESTING")

    def test_w06_traced_direct_pre_revision_preserves_approval_graph(self):
        self.run_stages(lifecycle=True,active_v6=True,revision=True,planning_trace=True)

    def test_w06_traced_unit_pre_reapproval_retains_both_projections(self):
        self.run_stages(lifecycle=True,active_v6=True,revision=True,unit_revision=True,planning_trace=True)

    def test_w06_traced_explicit_verification_revision_lifecycle(self):
        self.run_stages(lifecycle=True,active_v6=True,revision=True,unit_revision=True,
                        planning_trace=True,verification_reapproval=True)

    def test_scheduled_early_retry_reservation_and_reapproval(self):
        self.run_stages(lifecycle=True,active_v6=True,capture="greenfield",schedule_retry=True)

    def test_scheduled_writer_retry_and_earlier_dispatch_after_writer_refusals(self):
        self.run_stages(lifecycle=True,active_v6=True,capture="greenfield",schedule_retry="writer")

    def test_vp011_foreign_out_of_scope_file_is_refused_naming_the_path(self):
        diagnostic, before, after = self.run_stages(lifecycle=True, active_v6=True, foreign_scope=True)
        self.assertEqual(after, before)
        self.assertIn("src/foreign.py", diagnostic)

    def test_vp020_testing_blocked_requires_blocker_first(self):
        diagnostic, before, after = self.run_stages(lifecycle=True, active_v6=True, blocker_preflight=True)
        self.assertEqual(after, before)
        # Both terms and the required ordering must be present; prose may name
        # the blocker before the publication command (or vice versa).
        self.assertIn("execution.blocker", diagnostic)
        self.assertIn("ordinary-publish", diagnostic)
        self.assertIn("before BLOCKED publication", diagnostic)

    def test_local_operator_claimed_recovery_refusals_partial_cleanup_and_audit(self):
        self.run_stages(lifecycle=True,preparation=True,owner_recovery="started",active_v6=True,local_operator=True)

    def local_claimed_family(self,*,root,ws,save,workflow,folder,state_ref,active,claim,did,agent,stage,source,dispatch,status):
        """PRE-O-008/009/012 (REQ-006, REQ-011, VP-006/007/010): local operator recovery of one claimed boundary."""
        from test_knowledge_operator_recovery import ScriptedConsole, operator_module, session_digest
        from knowledge_owner_recovery import effective_owner
        import io
        from contextlib import redirect_stdout
        persisted=json.loads((root/state_ref).read_text(encoding="utf-8"))
        old="a"*64
        # The v6 driver pre-records a completed native chain; this family needs a claimed boundary that only started.
        (root/lifecycle_ref(workflow,active,"terminal")).unlink()
        admission=save(lifecycle_ref(workflow,active,"admitted"),{"contract":"knowledge-core-native-admission/v1",
            "workflow_id":workflow,"boundary":active,"claim":claim,"dispatch_id":did,"role":agent,"state":stage,
            "owner":old,"tool_call_id":"call","index":0})
        started=save(lifecycle_ref(workflow,active,"started"),{"contract":"knowledge-core-native-start/v1",
            "admission":admission,"child_id":"child","session_sha256":"b"*64})
        parent=save(folder+"core-parent-live.json",{"contract":"knowledge-core-parent/v1","workflow_id":workflow,
            "owner":old,"state":stage,"role":agent,"entry":"fixture","claim":claim,"boundary":active,"id":"child",
            "session_sha256":"b"*64,"call_id":"call"})
        worker=save(folder+"core-delegated-writer-live.json",{"contract":"knowledge-core-delegated-writer/v1",
            "workflow_id":workflow,"parent_id":"child","child_id":"child.worker","parent_tool_call_id":"nested",
            "claim":claim,"allowed_paths":[source]})
        operator_module(self)
        new_session=root.parent/"local-new-main.jsonl"  # outside the workspace so it is no baseline delta
        new_session.write_text("{}\n")
        new_owner=session_digest(new_session)
        if status.startswith("bind_takeover"):
            from types import SimpleNamespace
            from test_knowledge_operator_recovery import registered_bind, checkout_inventory, reopened_mutation
            from knowledge_core import prepare, closed, controls_for_state
            from check_knowledge_targets import capture_v2_baseline
            w = SimpleNamespace(root=root, workflow=workflow, new_session=new_session)
            parent_bytes = (root / parent["ref"]).read_bytes()
            foreign = json.loads(parent_bytes)
            foreign["claim"] = {"ref": "foreign", "sha256": "c"*64}
            (root / parent["ref"]).write_bytes(canonical_bytes(foreign))
            inventory = checkout_inventory(root)
            refused = registered_bind(self, w)
            self.assertTrue(refused["result"].get("isError"), refused)
            self.assertEqual(checkout_inventory(root), inventory)
            (root / parent["ref"]).write_bytes(parent_bytes)
            ws.write(source, "unfinished takeover mutation\n")
            source_bytes = (root / source).read_bytes()
            matrix = status == "bind_takeover_matrix"
            extra, removed = "src/refund/takeover_extra.py", "src/misc/c.py"
            if matrix:
                ws.write(extra, "retained new file\n")
                (root / removed).unlink()
            history = list(persisted["history"])
            approval = copy.deepcopy(persisted["approval"])
            binding = current_binding(root, workflow, raw=True)
            fault = "exit" if status in ("bind_takeover_crash", "bind_takeover_resume_crash") else "replace" if status == "bind_takeover_replace" else None
            result = registered_bind(self, w, after_cas=fault)
            if fault:
                self.assertTrue(result["result"].get("isError"), result)
                committed = json.loads((root / state_ref).read_bytes())["execution"]["project_knowledge"]
                self.assertEqual(len(committed["owner_transfers"]), 1)
                self.assertTrue((root / parent["ref"]).exists())
                self.assertTrue((root / worker["ref"]).exists())
                if status != "bind_takeover_resume_crash":
                    mutation = reopened_mutation(self, w, source)
                    self.assertTrue(mutation["verdict"] and mutation["verdict"].get("block"), mutation)
                    self.assertRegex(mutation["verdict"]["reason"], "(?i)takeover.*explicit rebind")
                if status == "bind_takeover_resume_crash":
                    current_state = (root / state_ref).read_bytes()
                    crashed = registered_bind(self, w, after_cas="exit")
                    self.assertTrue(crashed["result"].get("isError"), crashed)
                    self.assertEqual((root / state_ref).read_bytes(), current_state)
                    lock = root / (".agents/orchestration/runtime/" + workflow + "-core-update.lock")
                    retained = json.loads(lock.read_bytes())
                    self.assertEqual(retained["operation"], "recover-owner-cleanup")
                    self.assertEqual(retained["expected_state_sha256"], sha256(current_state))
                    self.assertIsNone(retained["boundary"])
                if fault == "replace":
                    foreign_bytes = (root / parent["ref"]).read_bytes()
                    self.assertEqual(foreign_bytes, b"foreign replacement after CAS")
                    refused = registered_bind(self, w)
                    self.assertTrue(refused["result"].get("isError"), refused)
                    self.assertEqual((root / parent["ref"]).read_bytes(), foreign_bytes)
                    self.assertTrue((root / worker["ref"]).exists())
                    (root / parent["ref"]).write_bytes(parent_bytes)
                    mutation = reopened_mutation(self, w, source)
                    self.assertTrue(mutation["verdict"] and mutation["verdict"].get("block"), mutation)
                result = registered_bind(self, w)
                self.assertEqual(result["prompts"], [])
            else:
                self.assertEqual(len(result["prompts"]), 1)
            self.assertFalse(result["result"].get("isError"), result)
            persisted = json.loads((root / state_ref).read_bytes())
            k = persisted["execution"]["project_knowledge"]
            self.assertEqual((root / source).read_bytes(), source_bytes)
            self.assertEqual(persisted["history"], history)
            self.assertEqual(persisted["approval"], approval)
            self.assertEqual(current_binding(root, workflow, raw=True), binding)
            self.assertEqual(current_binding(root, workflow)["session_sha256"], new_owner)
            self.assertFalse((root / parent["ref"]).exists())
            self.assertFalse((root / worker["ref"]).exists())
            if fault:
                self.assertIsNone(reopened_mutation(self, w, source)["verdict"])
            self.assertFalse((root / lifecycle_ref(workflow, active, "terminal")).exists())
            resolution = json.loads((root / k["boundary_history"][-1]["ref"]).read_bytes())
            self.assertEqual(resolution["outcome"], "interrupted")
            self.assertIn("takeover_cessation", resolution)
            self.assertIn("partial_mutation", resolution)
            self.assertIsNone(resolution["return"])
            self.assertIsNone(resolution["acceptance"])
            self.assertEqual(k["results"], [])
            self.assertNotIn("partial_recovery", k)
            if matrix:
                self.assertEqual((root / extra).read_bytes(), b"retained new file\n")
                self.assertFalse((root / removed).exists())
                partial = json.loads((root / resolution["partial_mutation"]["ref"]).read_bytes())
                self.assertEqual(partial["changed_paths"], sorted([source, extra, removed]))
            closed(root, workflow, k)
            retry = copy.deepcopy(dispatch)
            retry["dispatch_id"] = "bind-takeover-retry"
            retry_request = {"dispatch": save(folder+"bind-retry-dispatch.json", retry),
                             "allowed_paths": [source]}
            prepared = prepare(root, persisted, retry_request)
            next_boundary = prepared["boundary"]
            self.assertEqual(next_boundary["native_owner"], new_owner)
            self.assertEqual(next_boundary["owner_epoch"], 1)
            self.assertEqual(prepared["baseline"], capture_v2_baseline(
                root, controls=controls_for_state(root, persisted)))
            self.assertEqual(prepared["baseline"]["entries"][source]["sha256"], sha256(source_bytes))
            again = registered_bind(self, w)
            self.assertFalse(again["result"].get("isError"), again)
            self.assertEqual(again["prompts"], [])
            self.assertEqual(len(json.loads((root / state_ref).read_bytes())["execution"]["project_knowledge"]["owner_transfers"]), 1)
            if status == "bind_takeover_epoch_order":
                from knowledge_recovery import no_start
                from knowledge_owner_recovery import verify_historical_owner_epochs
                for name in ("baseline", "preflight"):
                    retry_request[name] = save(folder+"epoch-order-"+name+".json", prepared[name])
                boundary = {**next_boundary, **{name: retry_request[name] for name in ("baseline", "preflight")}}
                retry_active = save(folder+"epoch-order-boundary.json", boundary)
                retry_request["boundary"] = retry_active
                publish_update(root, state_ref, sha256((root / state_ref).read_bytes()), "arm", retry_request)
                armed_state = json.loads((root / state_ref).read_bytes())
                diagnostic = save(folder+"epoch-order-no-start.json", {
                    "contract": "knowledge-core-no-start/v1", "workflow_id": workflow,
                    "boundary": retry_active, "dispatch_id": retry["dispatch_id"],
                    "outcome": "not_started", "source": "cooperating-dispatch-owner",
                    "reason": "Fixture deliberately never dispatched this arm"})
                resolution = save(folder+"epoch-order-resolution.json",
                    no_start(root, armed_state, {"diagnostic": diagnostic})["resolution"])
                publish_update(root, state_ref, sha256((root / state_ref).read_bytes()), "no-start",
                               {"diagnostic": diagnostic, "resolution": resolution})
                audited_state = json.loads((root / state_ref).read_bytes())
                records = closed(root, workflow, audited_state["execution"]["project_knowledge"], historical=True)
                self.assertEqual([b["owner_epoch"] for b, _ in records], [0, 1])
                verify_historical_owner_epochs(root, audited_state, records)
                before = checkout_inventory(root)
                with self.assertRaisesRegex(CheckError, "Boundary owner epoch differs from retained transfer order"):
                    verify_historical_owner_epochs(root, audited_state, list(reversed(records)))
                self.assertEqual(checkout_inventory(root), before)
            return {"persisted": persisted}
        def run(console,*extra,command="recover"):
            module=operator_module(self)
            out=io.StringIO()
            with redirect_stdout(out):
                code=module.main([command,"--root",str(root),"--workflow",workflow,*extra],console=console)
            return code,out.getvalue()+"\n"+console.text
        def recover(**kw):
            return run(ScriptedConsole(workflow,**kw),"--new-owner",new_owner)
        def unchanged(label,expected_exit=1,pattern=None):
            before=(root/state_ref).read_bytes()
            code,output=recover()
            self.assertEqual(code,expected_exit,label+": "+output[-500:])
            if pattern: self.assertRegex(output,pattern,label)
            self.assertEqual((root/state_ref).read_bytes(),before,label)
        # Refusal variants: injected, asserted, then removed again.
        outputs=persisted["metadata"]["raw_context"]["agent_outputs"]
        persisted["metadata"]["raw_context"]["agent_outputs"]=outputs+[{"dispatch_id":did}]
        original=(root/state_ref).read_bytes()
        save(state_ref,persisted)
        unchanged("indexed return",pattern="indexed_return_requires_ordinary_reconciliation")
        (root/state_ref).write_bytes(original)
        lock=root/(".agents/orchestration/runtime/"+workflow+"-bootstrap.lock")
        lock.write_text("{}")
        unchanged("retained bootstrap lock",pattern="(?i)bootstrap lock")
        lock.unlink()
        k=persisted["execution"]["project_knowledge"]
        # The planner-window refusal needs a genuine B4-profiled state; this unprofiled staged fixture cannot reach it
        # without stubbing production gates, so it is reported as a gap, not asserted here.
        for field,pattern in (("partial_recovery","(?i)partial recovery"),):
            mutated=json.loads(original); mutated["execution"]["project_knowledge"][field]=claim
            save(state_ref,mutated)
            unchanged(field,pattern=pattern)
            (root/state_ref).write_bytes(original)
        foreign=json.loads((root/parent["ref"]).read_text(encoding="utf-8")); foreign["claim"]={"ref":"x","sha256":"c"*64}
        save(parent["ref"],foreign)
        unchanged("foreign marker",pattern="(?i)marker")
        (root/parent["ref"]).write_bytes(json.dumps({"contract":"knowledge-core-parent/v1","workflow_id":workflow,
            "owner":old,"state":stage,"role":agent,"entry":"fixture","claim":claim,"boundary":active,"id":"child",
            "session_sha256":"b"*64,"call_id":"call"},separators=(",",":")).encode())
        save(parent["ref"],json.loads((root/parent["ref"]).read_text(encoding="utf-8")))
        veto=save(lifecycle_ref(workflow,active,"vetoed"),{"contract":"knowledge-core-native-veto/v1","workflow_id":workflow,
            "boundary":active,"claim":claim,"dispatch_id":did,"role":agent,"state":stage,"owner":old,
            "tool_call_id":"call","index":0,"reason":"fixture veto"})
        # A known no-start is a claimed boundary with a veto and no admission/start; hide those records for this refusal only.
        hidden={r["ref"]:(root/r["ref"]).read_bytes() for r in (admission,started)}
        for ref in hidden: (root/ref).unlink()
        unchanged("known no-start",pattern="core-no-start")
        for ref,raw in hidden.items(): (root/ref).write_bytes(raw)
        (root/veto["ref"]).unlink()
        # Partial workspace delta: captured before restoration, exit 3, no state change; commit refused until restored.
        source_path=root/source
        baseline_bytes=source_path.read_bytes() if source_path.exists() else None
        ws.write(source,"abandoned partial mutation\n")
        before=(root/state_ref).read_bytes()
        code,output=recover()
        self.assertEqual(code,3,output[-600:])
        self.assertEqual((root/state_ref).read_bytes(),before)
        declarations=sorted((root/folder).glob("core-operator-*retirement*"))
        self.assertTrue(declarations,"declaration with the observed delta must be retained")
        declaration=declarations[-1]
        self.assertIn(source,declaration.read_text(encoding="utf-8"))
        ref={"ref":str(declaration.relative_to(root)).replace("\\","/"),"sha256":sha256(declaration.read_bytes())}
        commit_args=("--declaration",ref["ref"])
        code,output=run(ScriptedConsole(workflow),*commit_args,command="commit")
        self.assertEqual(code,1,"commit before restoration must be refused: "+output[-500:])
        self.assertEqual((root/state_ref).read_bytes(),before)
        if baseline_bytes is None: source_path.unlink()
        else: source_path.write_bytes(baseline_bytes)
        crash=patch("knowledge_owner_recovery.cleanup",side_effect=OSError("fixture crash"))
        with crash:
            code,output=run(ScriptedConsole(workflow),*commit_args,command="commit")
        self.assertEqual(code,0,"post-CAS cleanup crash must report committed: "+output[-500:])
        crash_result=[json.loads(line) for line in output.splitlines() if line.startswith("{") and "publication_status" in line]
        self.assertEqual(len(crash_result),1,output[-500:])
        self.assertEqual(crash_result[0]["publication_status"],"committed")
        self.assertTrue(crash_result[0]["cleanup_pending"])
        persisted=json.loads((root/state_ref).read_text(encoding="utf-8"))
        k=persisted["execution"]["project_knowledge"]
        self.assertEqual(len(k["owner_transfers"]),1,"post-CAS crash must leave the transfer committed")
        self.assertIn(source,declaration.read_text(encoding="utf-8"),"declaration still retains the delta")
        resolution=json.loads((root/k["boundary_history"][-1]["ref"]).read_text(encoding="utf-8"))
        self.assertEqual(resolution["outcome"],"interrupted")
        self.assertEqual(resolution["operator_cessation"],k["owner_transfers"][-1])
        self.assertNotIn("external_cessation",[n for n,v in resolution.items() if v])
        self.assertIsNone(resolution["return"]); self.assertIsNone(resolution["acceptance"])
        self.assertEqual(k["results"],[])
        self.assertTrue((root/parent["ref"]).exists(),"cleanup crashed before removing recorded controls")
        before=save(state_ref,persisted)
        cleanup=publish_update(root,state_ref,before["sha256"],"recover-owner-cleanup",{"retirement":k["owner_transfers"][-1]})
        self.assertEqual(cleanup["outcome"],"owner_recovery_cleanup")
        self.assertFalse((root/parent["ref"]).exists()); self.assertFalse((root/worker["ref"]).exists())
        again=publish_update(root,state_ref,sha256((root/state_ref).read_bytes()),"recover-owner-cleanup",{"retirement":k["owner_transfers"][-1]})
        self.assertEqual(again["outcome"],"owner_recovery_cleanup")
        self.assertEqual(sha256((root/state_ref).read_bytes()),before["sha256"],"replayed cleanup is a state-byte no-op")
        self.assertEqual(current_binding(root,workflow)["session_sha256"],new_owner)
        # VP-005: the next real prepared boundary after the local recovery carries owner_epoch 1 and the new owner.
        from knowledge_core import prepare
        retry=copy.deepcopy(dispatch); retry["dispatch_id"]="local-owner-retry"
        next_boundary=prepare(root,persisted,{"dispatch":save(folder+"local-retry-dispatch.json",retry),
                                              "allowed_paths":[source]})["boundary"]
        self.assertEqual(next_boundary["owner_epoch"],1)
        self.assertEqual(next_boundary["native_owner"],new_owner)
        return {"persisted":persisted,"resolution":k["boundary_history"][-1],"declaration":declaration,
                "commit_path":root/k["owner_transfers"][-1]["ref"]}

    def local_historical_audit(self,*,root,workflow,persisted,declaration,commit_path,active,historical):
        """VP-010: the retained local lineage audits clean at a real terminal state, and each tamper is refused."""
        self.assertEqual(historical(root,persisted)["resolution_count"],1)
        # Run the exact historical owner pass against real retained signed/
        # cooperative lineage, not synthetic receipt hashes.
        import knowledge_owner_recovery as owners
        from knowledge_core import closed
        records=closed(root,workflow,persisted["execution"]["project_knowledge"],historical=True)
        with patch.object(owners,"transfers",wraps=owners.transfers) as replay:
            owners.verify_historical_owner_epochs(root,persisted,records)
            self.assertEqual(replay.call_count,1)
        boundary_path=root/active["ref"]
        for label,target in (("declaration",declaration),("commit record",commit_path),("boundary owner_epoch",boundary_path)):
            original_bytes=target.read_bytes()
            if label=="boundary owner_epoch":
                tampered=json.loads(original_bytes); tampered["owner_epoch"]=tampered.get("owner_epoch",0)+1
                target.write_bytes(json.dumps(tampered).encode())
            else:
                target.write_bytes(original_bytes+b" ")
            with self.assertRaises(CheckError,msg="tampered "+label):
                historical(root,persisted)
            target.write_bytes(original_bytes)
        self.assertEqual(historical(root,persisted)["resolution_count"],1)

    def test_review_and_remediation_settled_cancellation_across_deliveries(self):
        for name in ("wf_feature_development", "wf_bug_resolving", "wf_quick_update"):
            for stage in ("CODE_REVIEW", "REMEDIATION"):
                with self.subTest(workflow=name, stage=stage):
                    result = self.run_stages(lifecycle=True, active_v6=True, workflow_name=name,
                                             remediation="production" if stage == "REMEDIATION" else None,
                                             idle_cancel_stage=stage)
                    self.assertEqual(result, "idle_cancelled")

    def test_recovered_no_start_can_block_and_cancel_without_fabricated_return(self):
        self.run_stages(lifecycle=True, active_v6=True, recovery_cancel=True)

    def test_candidate_blocked_implementation_resume(self):
        self.run_stages(lifecycle=True, active_v6=True, resume=True)

    def test_w01b_armed_stop_fence_no_start_then_cancel(self):
        self.run_stages(lifecycle=True, active_v6=True, recovery_cancel=True, stop_fence=True)

    def test_w01b_claimed_started_stop_retains_fence(self):
        self.run_stages(lifecycle=True, active_v6=True, stop_claimed=True)

    def test_w01b_claimed_completed_stop_reconciles_without_new_execution(self):
        self.run_stages(lifecycle=True, active_v6=True, stop_claimed=True,
                        stop_native_terminal=True)

    def test_w01b_bound_indexed_prepared_stop_reconciles_original(self):
        self.run_stages(lifecycle=True, active_v6=True, stop_indexed=True,
                        idle_cancel_stage="IMPLEMENTATION")

    def test_w01b_stop_retains_partial_mutation_and_knowledge_debt(self):
        self.run_stages(lifecycle=True, active_v6=True, capture="greenfield",
                        stop_claimed=True, stop_native_terminal=True, stop_partial=True)

    def test_w01a_default_v6_accepted_implementation_refusal_can_stop(self):
        self.run_stages(lifecycle=True, active_v6=True, implementation_refusal_stop=True)

    def test_w01a_direct_cancel_after_accepted_implementation_and_release(self):
        self.run_stages(lifecycle=True,active_v6=True,idle_cancel_stage="IMPLEMENTATION")

    def test_w01a_direct_cancel_after_accepted_tester_preserves_verdict(self):
        self.run_stages(lifecycle=True,active_v6=True,idle_cancel_stage="TESTING")

    def test_w01a_operational_block_after_accepted_return_resume_and_complete(self):
        self.run_stages(lifecycle=True,active_v6=True,idle_operational_stage="IMPLEMENTATION")



    INCIDENT_FIXTURE=REPO_ROOT/".agents/tests/fixtures/pre_incident_n4/pre-test-report.md"
    INCIDENT_SHA="3b31b18fcdcf1cb6c351c3cb4a12047be408357640eee7086c208d1582129cd6"

    def close_refuses_incident_fixture(self,root,state_ref,folder,report_path,raw_report,stage_tool):
        """PRE-O-014 / VP-012 + VP-016: exact incident bytes in the canonical PRE slot, refused before any publication."""
        fixture=CandidateIntegrationTests.INCIDENT_FIXTURE.read_bytes()
        self.assertEqual(sha256(fixture.replace(b"\r\n",b"\n")),CandidateIntegrationTests.INCIDENT_SHA)
        first=next(n for n,line in enumerate(fixture.decode("utf-8").splitlines(),1) if line.startswith("    - {"))
        def snapshot():
            state=json.loads((root/state_ref).read_text(encoding="utf-8"))
            return {"state":(root/state_ref).read_bytes(),"history":state["history"],
                    "outputs":state["metadata"]["raw_context"]["agent_outputs"],"artifacts":state["artifacts"],
                    "listing":sorted(p.name for p in (root/folder).iterdir())}
        # The incident report carries its own cycle token. Adopt that token as this fixture cycle's token (state and
        # envelope) so the stage-return guard accepts the report as current and close reaches preseal validation.
        incident_token=re.search(rb"cycle_token: (pre-[0-9a-f]{32})",fixture).group(1).decode()
        original_state=(root/state_ref).read_bytes()
        envelope_path=root/(folder+"tester-dispatch-envelope.json")
        original_envelope=envelope_path.read_bytes()
        aligned=json.loads(original_state)
        aligned["execution"]["dispatch_return"]["cycle_token"]=incident_token
        (root/state_ref).write_bytes(canonical_bytes(aligned))
        envelope=json.loads(original_envelope)
        envelope["cycle_token"]=incident_token
        envelope_path.write_bytes(json.dumps(envelope).encode("utf-8"))
        before=snapshot()
        report_path.write_bytes(fixture)
        try:
            refused=stage_tool("close",expected=1)
            after=snapshot()
        finally:
            report_path.write_bytes(raw_report)
            (root/state_ref).write_bytes(original_state)
            envelope_path.write_bytes(original_envelope)
        self.assertFalse(refused["runtime_updated"])
        self.assertRegex(refused["errors"][0],
            r"^PRE report pre_test_report\.observations\[0\] at line "+str(first)+": .+")
        self.assertEqual(after["state"],before["state"])
        for key in ("history","outputs","artifacts"):
            self.assertEqual(after[key],before[key],key)
        self.assertEqual(sorted(set(after["listing"])-set(before["listing"])),[],
                         "refused close must not publish a delivery revision, artifact snapshot or seal")
        self.assertEqual(report_path.read_bytes(),raw_report)

    def run_s_stages(self, **kwargs):
        """Dedicated isolated-S driver: genuine bootstrap with the fixture-local writer switch, no synthetic B/F flags."""
        kwargs.setdefault("lifecycle", True)
        kwargs.setdefault("active_v6", True)
        with s_writer_enabled():
            return CandidateIntegrationTests.run_stages(self, s_profile=True, **kwargs)

    def test_publisher_s2_claim_authority(self):
        self.run_stages(lifecycle=True, active_v6=True, publisher_s2="authority")

    def test_publisher_s2_fresh_return_and_late_fences(self):
        self.run_stages(lifecycle=True, active_v6=True, publisher_s2="fresh")

    def test_publisher_s2_original_index_and_late_fences(self):
        self.run_stages(lifecycle=True, active_v6=True, publisher_s2="indexed")

    def test_publisher_s2_verified_failure_is_not_success(self):
        self.run_stages(lifecycle=True, active_v6=True, publisher_s2="failure")

    def test_publisher_s2_review_receipt_readiness(self):
        self.run_stages(lifecycle=True, active_v6=True, publisher_s2="review")
        self.run_stages(lifecycle=True, active_v6=True, publisher_s2="review_failure")

    def publisher_s2_claim_checks(self, root, state_ref, request, claim, source, verification):
        """PRE-O-001: actual publisher refusals, with each disposable preimage restored."""
        from knowledge_lifecycle import BINDING
        original = (root/state_ref).read_bytes()
        state = json.loads(original)
        active = request["boundary"]
        boundary = json.loads((root/active["ref"]).read_bytes())
        claim_request = {"boundary": active, "claim": claim}
        binding = root/BINDING
        binding_bytes = binding.read_bytes()
        intent = state["execution"]["project_knowledge"]["intent"]
        intent_path = root/intent["ref"]
        intent_bytes = intent_path.read_bytes()
        baseline_path = root/(source if boundary["role"] == "implementer" else verification)
        baseline_bytes = baseline_path.read_bytes() if baseline_path.exists() else None
        for scenario in ("changed_binding", "missing_binding", "approval", "provenance",
                         "stage", "baseline"):
            with self.subTest(publisher_s2_claim=scenario, role=boundary["role"]):
                try:
                    changed = copy.deepcopy(state)
                    if scenario == "changed_binding":
                        binding.write_bytes(canonical_bytes({**json.loads(binding_bytes), "session_sha256": "e"*64}))
                    elif scenario == "missing_binding":
                        binding.unlink()
                    elif scenario == "approval":
                        changed["approval"]["approved_verification_scope"] = []
                    elif scenario == "provenance":
                        intent_path.write_bytes(intent_bytes+b" ")
                    elif scenario == "stage":
                        changed["active_agent"] = "code_reviewer"
                    elif scenario == "baseline":
                        baseline_path.parent.mkdir(parents=True, exist_ok=True)
                        baseline_path.write_bytes((baseline_bytes or b"")+b"unapproved baseline drift\n")
                    (root/state_ref).write_bytes(canonical_bytes(changed))
                    preimage = (root/state_ref).read_bytes()
                    with self.assertRaises(CheckError):
                        publish_update(root, state_ref, sha256(preimage), "claim", claim_request)
                    self.assertEqual((root/state_ref).read_bytes(), preimage)
                finally:
                    (root/state_ref).write_bytes(original)
                    binding.write_bytes(binding_bytes)
                    intent_path.write_bytes(intent_bytes)
                    if baseline_bytes is None:
                        baseline_path.unlink(missing_ok=True)
                    else:
                        baseline_path.write_bytes(baseline_bytes)

    def publisher_s2_final_checks(self, root, state_ref, request, resolution_request,
                                 payload, stage, active, claim, source, dependency=None):
        """PRE-O-002/003: mutate external facts only after real candidate staging."""
        from knowledge_activation import _temporary as stage_bytes
        from knowledge_finalization import journal_ref, read_prepared
        from knowledge_lifecycle import BINDING
        original = (root/state_ref).read_bytes()
        expected = sha256(original)
        workflow = json.loads(original)["workflow_id"]
        folder = f".agents/orchestration/runtime/{workflow}-evidence/"
        def save_probe(name, value):
            ref = folder+"publisher-s2-"+stage.lower()+"-"+name+".json"
            raw = canonical_bytes(value)
            (root/ref).write_bytes(raw)
            return {"ref": ref, "sha256": sha256(raw)}
        if stage == "IMPLEMENTATION":
            wrong = save_probe("wrong-dispatch", {**payload, "dispatch_id": "foreign-dispatch"})
            with self.subTest(publisher_s2_return="wrong_dispatch"):
                with self.assertRaises(CheckError):
                    publish_update(root, state_ref, expected, "finalize-return", {**request, "return": wrong})
                self.assertEqual((root/state_ref).read_bytes(), original)
            contradictory = copy.deepcopy(payload)
            contradictory["result"]["compile_validation"]["result"] = "failed"
            wrong_compile = save_probe("contradictory-compile", contradictory)
            with self.subTest(publisher_s2_return="contradictory_compile"):
                with self.assertRaises(CheckError):
                    publish_update(root, state_ref, expected, "finalize-return", {**request, "return": wrong_compile})
                self.assertEqual((root/state_ref).read_bytes(), original)
            with self.subTest(publisher_s2_return="conflicting_index"):
                conflict = json.loads(original)
                rows = conflict["metadata"]["raw_context"]["agent_outputs"]
                matching = [e for e in rows if e.get("dispatch_id") == payload["dispatch_id"]]
                row = matching[0] if matching else {
                    "result_contract": "result-contract/v1", "dispatch_id": payload["dispatch_id"],
                    "agent": payload["agent"], "variant": payload["variant"],
                    "result_ref": request["return"]["ref"], "acceptance_ref": resolution_request["acceptance"]["ref"]}
                rows.append({**row, "result_ref": wrong["ref"]})
                try:
                    conflict_raw = canonical_bytes(conflict)
                    (root/state_ref).write_bytes(conflict_raw)
                    with self.assertRaises(CheckError):
                        publish_update(root, state_ref, sha256(conflict_raw), "finalize-return", request)
                    self.assertEqual((root/state_ref).read_bytes(), conflict_raw)
                finally:
                    (root/state_ref).write_bytes(original)
            with self.subTest(publisher_s2_return="pre_replace_interruption"):
                with patch("knowledge_activation.replace_locked", side_effect=OSError("publisher-s2 before replacement")):
                    with self.assertRaisesRegex(OSError, "publisher-s2 before replacement"):
                        publish_update(root, state_ref, expected, "finalize-return", request)
                self.assertEqual((root/state_ref).read_bytes(), original)
                _, prepared = read_prepared(root, workflow, active)
                self.assertEqual(prepared["source_state_sha256"], expected)
                self.assertEqual(prepared["request"], request)
                with self.assertRaises(CheckError):
                    publish_update(root, state_ref, expected, "commit", resolution_request)
                self.assertEqual((root/state_ref).read_bytes(), original)
        # Each independent fence is observed at its relevant frontier, rather than
        # multiplying all owner/delta probes across every delivery stage.
        paths = ({
            "return": root/request["return"]["ref"],
            "journal": root/journal_ref(workflow, active),
            "owner": root/BINDING,
            "lifecycle": root/lifecycle_ref(workflow, active, "terminal"),
            "live_writer": root/(folder+"core-delegated-writer-live.json"),
            "actual_delta": root/"src/publisher-s2-foreign.py",
        } if stage == "IMPLEMENTATION" else {})
        if dependency is not None:
            paths["pre_manifest" if stage == "PRE_IMPLEMENT_TESTING" else
                  "final_case_evidence" if stage == "TESTING" else "review_report"] = root/dependency
        for scenario, target in paths.items():
            with self.subTest(publisher_s2_late=scenario, stage=stage):
                before = target.read_bytes() if target.exists() else None
                def drift_after_stage(parent, raw):
                    temp = stage_bytes(parent, raw)
                    if scenario == "lifecycle":
                        target.unlink()
                    elif scenario == "owner":
                        target.write_bytes(canonical_bytes({**json.loads(before), "session_sha256": "e"*64}))
                    elif scenario == "live_writer":
                        target.write_bytes(canonical_bytes({
                            "contract": "knowledge-core-delegated-writer/v1", "workflow_id": workflow,
                            "parent_id": payload["dispatch_id"], "child_id": payload["dispatch_id"]+".worker",
                            "parent_tool_call_id": "nested", "claim": claim, "allowed_paths": [source]}))
                    else:
                        target.parent.mkdir(parents=True, exist_ok=True)
                        target.write_bytes((before or b"")+b" ")
                    return temp
                try:
                    with patch("knowledge_activation._temporary", side_effect=drift_after_stage):
                        with self.assertRaises(CheckError):
                            publish_update(root, state_ref, expected, "finalize-return", request)
                    self.assertEqual((root/state_ref).read_bytes(), original)
                finally:
                    if before is None:
                        target.unlink(missing_ok=True)
                    else:
                        target.write_bytes(before)

    def run_stages(self, *, lifecycle, preparation=False, remediation=None, workflow_name="wf_feature_development", advisor_only=False,
                   resume=False, revision=False, expand_scope=False,recovery_cancel=False,owner_recovery=False,active_v6=False,supplied_plan=False,capture=None,reject_review=False,reject_mutation=False,reject_artifact=False,sealed_recovery=False,shared_workspace=None,incident_close=False,local_operator=False,schedule_retry=False,blocker_preflight=False,index_refusal=False,foreign_scope=False,s_session=None,s_guard=False,s_infrastructure=False,
                   harness_lifecycle=False,harness_post_retry=False,harness_indexed_uncorrectable=False,
                   harness_correction_exhausted=False,full_matrix=False,open_capture=None,implementation_refusal_stop=False,idle_cancel_stage=None,idle_operational_stage=None,revision_debt_probe=False,closure_unindexed=False,stop_fence=False,stop_claimed=False,stop_native_terminal=False,stop_indexed=False,stop_partial=False,logical_staging=False,unit_revision=False,tester_facade=False,legacy_tester_seal=False,planning_trace=False,trace_units=False,remediation_units=False,verification_reapproval=False,capture_post_revision=False,capture_pre_revision=False,s_profile=False,s_limits=None,s_correct=False,s_prelude=None,s_replace=False,s_deferral=False,publisher_s2=None,legacy_signed_lease=False):
        protected_delivery = s_profile  # S delivery is protected indexed delivery with tester open/abandon.
        if s_profile:
            # Isolated S: genuine bootstrap on the v2 profile (fixture writer switch only); the profile alone selects it.
            self.assertTrue(lifecycle and active_v6 and not (harness_lifecycle or capture))
            if s_limits is None:
                s_limits = {}
        if verification_reapproval:
            self.assertTrue(revision and unit_revision and planning_trace and not remediation_units)
        # Real Git and checker; fixture child returns (not installed agents).
        if full_matrix:
            # One real v6 lifecycle whose every core stage takes a verified
            # failed attempt before its successful one (original six-stage
            # success/failure matrix, driven through the actual publishers).
            self.assertTrue(lifecycle and active_v6 and not (resume or revision or expand_scope
                            or harness_lifecycle or protected_delivery or capture or remediation not in (None,"production")
                            or workflow_name!="wf_feature_development"))
            preparation=True
            remediation="production"
        # This is not an authorized workflow transition or installed agent test.
        name = workflow_name
        ws = shared_workspace or Workspace(self, index=False)
        root = ws.root
        static_command="python .agents/scripts/validate_runtime_state.py"
        reuse_case="VP-002"
        with (root / ".git/info/exclude").open("a", encoding="utf-8") as handle:
            handle.write("\n.agents/orchestration/runtime/\n")
        if s_profile:
            # Real parent session transcripts: the actual capture parser and native lifecycle checks run on them.
            from harness_evidence_fixture import NativeEvidenceFixture, MODEL
            from capture_context_observation import capture as capture_observation, selected_gate
            ws.write(".codex/AGENTS.md", "Fixture gate\n")
        if harness_lifecycle:
            from workflow_definition import HARNESS_ENROLLMENT_ENABLED
            from harness_evidence_fixture import NativeEvidenceFixture, MODEL
            import knowledge_worktree as harness_worktree
            from capture_context_observation import capture as capture_observation, selected_gate
            self.assertFalse(HARNESS_ENROLLMENT_ENABLED)
            self.assertTrue(active_v6 and capture=="greenfield")
            linked = ws.outside / "harness-linked"
            subprocess.run(["git", "worktree", "add", "--detach", str(linked)],
                           cwd=root, check=True, capture_output=True)
            root = ws.root = linked
            ws.write(".codex/AGENTS.md", "Fixture gate\n")
        workflow = WORKFLOW_ID
        folder = f".agents/orchestration/runtime/{workflow}-evidence/"
        def save(ref, value):
            raw = canonical_bytes(value)
            ws.write(ref, raw.decode("utf-8"))
            return {"ref": ref, "sha256": sha256(raw)}
        plan = ".agents/plans/b07/implementation.md"
        source = "src/refund/new.py"
        expanded_source = "src/refund/additional.py"
        remediation_source = "src/refund/remediation.py" if capture_post_revision else expanded_source
        later_source = "src/refund/later.py"
        if capture_pre_revision:
            self.assertTrue(capture=="greenfield" and logical_staging and revision and unit_revision
                            and (not remediation or capture_post_revision) and not planning_trace)
            self.assertIn(int(capture_pre_revision),(1,2))
        if capture_post_revision:
            self.assertTrue(capture=="greenfield" and logical_staging and remediation=="production"
                            and expand_scope and not remediation_units and not planning_trace)
        staged_sources=([expanded_source] if logical_staging else [])+([later_source] if logical_staging=="same_side" else [])
        if owner_recovery == "bind_takeover_matrix":
            staged_sources += ["src/misc/c.py", "src/refund/takeover_extra.py"]
        verification = "tests/test_refund.py"
        plan_text="# fixture change\nREQ-001 VP-001 TASK-001\n"
        knowledge_paths=[]
        staging=None
        semantic_outcome="not_enabled"
        intent_outcome="not_enabled"
        if capture:
            # Exercise actual v2 policy/registry changes on the unmodified v6
            # implementation, while keeping synthetic runner evidence explicit.
            self.assertTrue(active_v6)
            self.assertFalse(preparation or (revision and not capture_pre_revision) or resume)
            if remediation:
                self.assertTrue((capture=="no-capture" and remediation_units and expand_scope)
                                or capture_post_revision)
            from test_check_knowledge_targets import INDEX, DOCS, REFUND, INDEX_HEAD, fence
            doc=DOCS[REFUND]
            if capture=="greenfield":
                knowledge_paths=[INDEX,doc]
                sources=f"src/refund/**, {verification}"
                plan_text+="\n"+fence("knowledge_bootstrap: true\nknowledge_targets:\n"
                     f"  - capability: {REFUND}\n    doc: {doc}\n"
                     "    operation: create\n    capture_class: new_capability\n    tasks: [TASK-001]\n"
                     "knowledge_registry_changes:\n"
                     f"  - capability: {REFUND}\n    doc: {doc}\n"
                     f"    operation: register\n    sources: [{sources}]\n    tasks: [TASK-001]\n")
                staging=save(folder+"staging.json",{"writer_dispatch_id":"implementation-1-1",
                    "before_writer_dispatch_ids":["pre_implement_testing-1-1"]+(
                        ["pre_implement_testing-1-2"] if schedule_retry else [])})["ref"]
                if logical_staging:
                    from knowledge_staging_schedule import UNIT_SCHEDULE_CONTRACT, UNIT_DEADLINE
                    plan_text=plan_text.replace("tasks: [TASK-001]", "tasks: [TASK-002]")
                    plan_text+="\n"+fence("execution_units:\n"
                        "  - unit_id: TASK-001\n    state: IMPLEMENTATION\n    role: implementer\n"
                        "    required: true\n    dependencies: []\n    change_ids: [CHG-001]\n"
                        f"    paths: [{source}]\n"
                        "  - unit_id: TASK-002\n    state: IMPLEMENTATION\n    role: implementer\n"
                        + ("    required: true\n    dependencies: [TASK-003]\n    change_ids: [CHG-002]\n"
                           if logical_staging=="same_side" else
                           "    required: true\n    dependencies: [TASK-001]\n    change_ids: [CHG-002]\n")
                        + f"    paths: [{expanded_source}, {INDEX}, {doc}"
                        + (f", {source}]\n    handover_paths: [{source}]\n" if logical_staging=="shared" else "]\n")
                        + ("  - unit_id: TASK-003\n    state: IMPLEMENTATION\n    role: implementer\n"
                           "    required: true\n    dependencies: [TASK-002]\n    change_ids: [CHG-003]\n"
                           f"    paths: [{expanded_source}]\n    handover_paths: [{expanded_source}]\n"
                           if logical_staging=="post_shared" else "")
                        + ("  - unit_id: TASK-003\n    state: IMPLEMENTATION\n    role: implementer\n"
                           "    required: true\n    dependencies: [TASK-001]\n    change_ids: [CHG-003]\n"
                           f"    paths: [{source}]\n    handover_paths: [{source}]\n"
                           if logical_staging=="skip_frontier" else "")
                        + ("  - unit_id: TASK-003\n    state: IMPLEMENTATION\n    role: implementer\n"
                           "    required: true\n    dependencies: [TASK-001]\n    change_ids: [CHG-003]\n"
                           f"    paths: [{source}]\n    handover_paths: [{source}]\n"
                           "  - unit_id: TASK-004\n    state: IMPLEMENTATION\n    role: implementer\n"
                           "    required: true\n    dependencies: [TASK-002]\n    change_ids: [CHG-004]\n"
                           f"    paths: [{later_source}]\n"
                           "  - unit_id: TASK-005\n    state: IMPLEMENTATION\n    role: implementer\n"
                           "    required: true\n    dependencies: [TASK-004]\n    change_ids: [CHG-005]\n"
                           f"    paths: [{later_source}]\n    handover_paths: [{later_source}]\n"
                           if logical_staging=="same_side" else ""))
                    staging=save(folder+"logical-staging.json",{"contract":UNIT_SCHEDULE_CONTRACT,
                        "writer_unit_id":"TASK-002","allowed_before_writer_units":["TASK-001","TASK-003"] if logical_staging=="same_side" else ["TASK-001"],
                        "allowed_before_writer_checkpoints":["PRE_IMPLEMENT_TESTING"],
                        "must_reconcile_by":UNIT_DEADLINE})["ref"]
                semantic_outcome="passed"
            else:
                self.assertEqual(capture,"no-capture")
                plan_text+="\n"+fence("knowledge_bootstrap: false\nknowledge_targets: []\n"
                     "no_knowledge_rationale:\n  - capability: unmapped\n    code: no_capability\n"
                     f"    capture_class: mechanical\n    paths: [{source}, {verification}]\n    note: Mechanical fixture.\n")
                semantic_outcome="enabled_no_capture_required"
            intent_outcome="passed"
        if unit_revision and not capture_pre_revision:
            self.assertTrue(revision and not capture)
            plan_text+="\n```yaml\nexecution_units:\n"
            plan_text+=("  - unit_id: TASK-001\n    state: IMPLEMENTATION\n    role: implementer\n"
                        "    required: true\n    dependencies: []\n    change_ids: [CHG-001]\n"
                        f"    paths: [{source}]\n"
                        + ("    task_ids: [TASK-001]\n" if planning_trace else "") + "```\n")
        if preparation:
            plan_text+="\n\x60\x60\x60yaml\npreparation_targets:\n  - surface_id: fixture-surface\n    path: "+source+"\n    kind: file\n    signature: fixture surface\n    task_ids: [TASK-001]\n    obligation_ids: [VP-001]\n\x60\x60\x60\n"
        if trace_units or remediation_units:
            self.assertTrue((planning_trace if trace_units else expand_scope and remediation=="production")
                            and not unit_revision and not logical_staging)
            plan_text+="\n```yaml\nexecution_units:\n  - unit_id: TASK-001\n    state: IMPLEMENTATION\n    role: implementer\n    required: true\n    dependencies: []\n    change_ids: [CHG-001]\n    paths: ["+source+"]\n```\n"
        if planning_trace:
            def trace_doc(value):
                return "\n\x60\x60\x60json\n"+json.dumps({"planning_trace_version":1,**value})+"\n\x60\x60\x60\n"
            plan_text+=trace_doc({"change_map":[{"id":"CHG-001","action":"modify","requirement_refs":["REQ-001"],"paths":[source]}]})
        ws.write(plan,plan_text)
        if lifecycle:
            orch = root / ".agents/orchestration"
            shutil.copytree(REPO_ROOT / ".agents/orchestration" / name, orch / name, dirs_exist_ok=True)
            shutil.copy2(REPO_ROOT / ".agents/orchestration/runtime-state.common.schema.json", orch)
            for slot in ("spec", "tasks", "verification_plan"):
                ws.write(f".agents/plans/b07/{slot}.md", "REQ-001 VP-001 "+("VP-002 " if s_deferral else "")+"TASK-001\n")
            if planning_trace:
                ws.write(".agents/plans/b07/spec.md",trace_doc({"requirements":[
                    {"id":"REQ-001","disposition":"change_required"},
                    {"id":"REQ-002","disposition":"regression_only"}]}))
                ws.write(".agents/plans/b07/tasks.md",trace_doc({"tasks":[
                    {"id":"TASK-001","state":"IMPLEMENTATION","role":"implementer","paths":[source],
                     "change_refs":["CHG-001"],"verification_refs":[],"pre_obligation_refs":[]},
                    {"id":"TASK-002","state":"PRE_IMPLEMENT_TESTING","role":"tester","paths":[verification],
                     "change_refs":[],"verification_refs":[],"pre_obligation_refs":["PRE-O-001"]},
                    {"id":"TASK-003","state":"TESTING","role":"tester","paths":[verification],
                     "change_refs":[],"verification_refs":["VP-001"],"pre_obligation_refs":[]}]}))
                ws.write(".agents/plans/b07/verification_plan.md",trace_doc({"verification_plan":{"cases":[
                    {"id":"VP-001","mandatory":True,"requirement_refs":["REQ-001","REQ-002"]}],
                    "verification_mapping":[{"pre_obligation_id":"PRE-O-001",
                        "requirement_or_case_ids":["REQ-001","VP-001"],"expected_result":"fixture"}]}}))
            ws.write(".agents/plans/b07/implementation-report.md", "fixture actual implementation report\n")
        shutil.copytree(REPO_ROOT / DATA_REL, root / DATA_REL, dirs_exist_ok=True)
        (root / GATE).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(REPO_ROOT / GATE, root / GATE)
        if shared_workspace is None:
            subprocess.run(["git", "add", "-f", "--", plan], cwd=root, check=True, capture_output=True)
            ws.commit("plan fixture")
        if not capture:
            ws.write(".agents/project-knowledge.json", '{"mode":"disabled"}')
        status = {}
        status_preview(root, argparse.Namespace(policy_snapshot=None), status)
        policy = save(folder+"knowledge-policy.json", status["policy_snapshot"])
        s_knowledge = None
        if s_profile:
            # Genuine creation: the exact pristine S fragment is published
            # through the real bootstrap before the delivery state exists.
            from knowledge_bootstrap import canonical_bytes as bootstrap_bytes, fragment as bootstrap_fragment, publish as bootstrap_publish
            from workflow_definition import S_CONTRACT_PROFILE
            if s_profile:
                # S pins complete configured retry defaults; the private copy stays out of the scope delta.
                config_ref = ".agents/orchestration/orchestration.config.json"
                (root / config_ref).parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(REPO_ROOT / config_ref, root / config_ref)
                if s_limits:
                    config = json.loads((root / config_ref).read_text(encoding="utf-8"))
                    config["retry_policy"]["workflows"][name]["limits"] = dict(s_limits)
                    (root / config_ref).write_text(json.dumps(config, indent=2) + "\n", encoding="utf-8")
                with (root / ".git/info/exclude").open("a", encoding="utf-8") as handle:
                    handle.write("\n" + config_ref + "\n")
            model_text = (root / ".agents/orchestration" / name / "state-model.md").read_text(encoding="utf-8")
            pristine = json.loads(re.search(r"## Runtime state template[\s\S]*?```json\n([\s\S]*?)\n```",model_text).group(1))
            pristine.update(workflow_id=workflow, workflow_definition_version=6)
            pristine["execution"]["project_knowledge"]=bootstrap_fragment(None,profile=S_CONTRACT_PROFILE)
            pristine["metadata"]["updated_at"]="2026-10-24T12:00:00+00:00"
            pristine_ref = f".agents/orchestration/runtime/{workflow}.json"
            pristine_raw = bootstrap_bytes(pristine)
            ws.write(pristine_ref, pristine_raw.decode("utf-8"))
            created = bootstrap_publish(root, pristine_ref, sha256(pristine_raw))
            self.assertEqual(created["outcome"], "ready")
            s_knowledge = created["project_knowledge"]
            policy = s_knowledge["policy"]
        artifacts = {"implementation_plan": plan}
        state = {"workflow_id": workflow, "workflow_name": name, "workflow_definition_version": 6,
                 "current_state": "PLAN_REVIEW", "artifacts": artifacts,
                 "approval": {"status": "approved", "knowledge_approval_ref": "fixture-approval",
                              "approved_scope": [source]+staged_sources+knowledge_paths, "approved_verification_scope": [verification]},
                 "execution": {"project_knowledge": s_knowledge if s_profile else fragment(policy)}}
        if harness_lifecycle:
            identity = save(folder + "core-worktree-identity.json", {"legacy": True})
            state["execution"]["project_knowledge"] = fragment(policy,
                profile="knowledge-core/harness-v1", worktree_identity=identity)
        if lifecycle:
            model_text = (root / ".agents/orchestration" / name / "state-model.md").read_text(encoding="utf-8")
            template = json.loads(re.search(r"## Runtime state template[\s\S]*?```json\n([\s\S]*?)\n```",model_text).group(1))
            template.update(workflow_id=workflow,workflow_definition_version=6,current_state="PLAN_REVIEW",
                            active_agent=model(root,name)[0]["PLAN_REVIEW"][0],status="running")
            template["approval"].update(state["approval"],required=True)
            template["execution"].update(state["execution"])
            template["metadata"]["updated_at"]="2026-10-24T12:00:00+00:00"
            template["artifacts"].update(artifacts)
            for slot in ("spec","tasks","verification_plan"):
                template["artifacts"][slot]=f".agents/plans/b07/{slot}.md"
            template["artifacts"]["implementation_report"]=".agents/plans/b07/implementation-report.md"
            template["artifacts"]["pre_test_execution_plan"]=folder+"pre-plan.json"
            template["artifacts"]["test_execution_plan"]=folder+"test-plan.json"
            save(folder+"pre-baseline.json",[])
            save(folder+"pre-plan.json",{"verification_plan_ref":template["artifacts"]["verification_plan"],
                "source_snapshot_ref":folder+"pre-baseline.json",
                "obligations":[{"requirement_or_case_ids":["REQ-001","VP-001"],"expected_result":"fixture"}]})
            save(folder+"test-plan.json",{"selected_cases":{"direct":["VP-001","VP-002"] if s_deferral else ["VP-001"],"impacted_regression":[],"conditional":[]},"unresolved_cases":[],
                "source_change_ref":template["artifacts"]["implementation_report"]})
            if planning_trace:
                pre_plan=json.loads((root/template["artifacts"]["pre_test_execution_plan"]).read_text(encoding="utf-8"))
                pre_plan["obligations"][0]["pre_obligation_id"]="PRE-O-001"
                save(template["artifacts"]["pre_test_execution_plan"],pre_plan)
                final_plan=json.loads((root/template["artifacts"]["test_execution_plan"]).read_text(encoding="utf-8"))
                final_plan["verification_plan_ref"]=template["artifacts"]["verification_plan"]
                save(template["artifacts"]["test_execution_plan"],final_plan)
            state=template
            artifacts=state["artifacts"]
        state_ref = f".agents/orchestration/runtime/{workflow}.json"
        if active_v6:
            self.assertTrue(lifecycle)
            from knowledge_lifecycle import BINDING
            # Explicit fixture binding; never represent this as a real OMP session.
            owner=sha256(os.path.realpath(s_session).encode()) if s_session else "a"*64
            approved=copy.deepcopy(state["approval"])
            planning={"wf_feature_development":"PLANNING","wf_bug_resolving":"FIX_PLANNING","wf_quick_update":"QUICK_PLANNING"}[name]
            if supplied_plan:
                planning={"wf_feature_development":"CODEBASE_EXPLORATION","wf_bug_resolving":"COMPLEXITY_ASSESSMENT"}[name]
            state.update(current_state=planning,active_agent=model(root,name)[0][planning][0])
            state["approval"].update(required=False,status="not_required")
            save(state_ref,state)
            save(BINDING,{"contract":"knowledge-core-session-binding/v1","workflow_id":workflow,
                          "state_ref":state_ref,"workspace":str(root.resolve()),"session_sha256":owner})
            if open_capture is not None and s_guard:
                open_capture("idle", planning, root)  # real main session pinned; unclaimed planner stage
            if local_operator:
                from test_knowledge_operator_recovery import operator_module
                operator_module(self)  # readiness: approved operator surface must exist
                # Fresh keyless local enrollment through the real API, before any transition (DEC-002).
                choice=save(folder+"local-trust-choice.json",{"answer":{"recovery_mode":"local_operator_cooperative"},
                            "accepted_assurance_limit":"cooperative limit"})
                enrolled=publish_update(root,state_ref,sha256((root/state_ref).read_bytes()),
                    "enroll-recovery-authority",{"mode":"local_operator_cooperative","trust_choice":choice})
                self.assertEqual(enrolled["outcome"],"recovery_authority_pinned")
                state=json.loads((root/state_ref).read_text(encoding="utf-8"))
            if owner_recovery=="sealed" or (owner_recovery and not local_operator):
                from knowledge_owner_recovery import observe
                keys=json.loads(subprocess.run(["node","-e",
                    "const c=require('node:crypto');const k=c.generateKeyPairSync('ed25519');process.stdout.write(JSON.stringify({pub:k.publicKey.export({format:'der',type:'spki'}).toString('base64'),priv:k.privateKey.export({format:'der',type:'pkcs8'}).toString('base64')}));"],
                    capture_output=True,text=True,check=True).stdout)
                save(BINDING,{"contract":"knowledge-core-session-binding/v1","workflow_id":workflow,
                    "state_ref":state_ref,"workspace":str(root.resolve()),"session_sha256":owner,
                    "recovery_public_key_sha256":sha256(keys["pub"].encode("utf-8"))})
                signed_recovery=bool(owner_recovery) and owner_recovery!="sealed"
                if signed_recovery:
                    # Signed in-stage recovery: pin fresh before any transition or intent; refusals checked here.
                    with self.assertRaises(CheckError):
                        observe(root,state,{"new_owner":"e"*64})
                    with self.assertRaisesRegex(CheckError,"operator-provisioned"):
                        publish_update(root,state_ref,sha256((root/state_ref).read_bytes()),"enroll-recovery-authority",{"public_key":"invalid"})
                enrolled=publish_update(root,state_ref,sha256((root/state_ref).read_bytes()),
                    "enroll-recovery-authority",{"public_key":keys["pub"]})
                self.assertEqual(enrolled["outcome"],"recovery_authority_pinned")
                state=json.loads((root/state_ref).read_text(encoding="utf-8"))
                if signed_recovery:
                    with self.assertRaises(CheckError):
                        publish_update(root,state_ref,sha256((root/state_ref).read_bytes()),"enroll-recovery-authority",{"public_key":keys["pub"]})
            if supplied_plan and name=="wf_bug_resolving":
                updated=copy.deepcopy(state)
                updated["planning"].update(mode="full",complexity="complex",risk_level="high")
                before=save(state_ref,state)
                publish_transition(root,state_ref,before["sha256"],{"candidate":save(folder+"bug-classification.json",updated)},update=True)
                state=json.loads((root/state_ref).read_text(encoding="utf-8"))
                self.assertEqual(state["planning"]["mode"],"full")
        registration=None
        if preparation and active_v6:
            # Use a newly captured scope for the malformed plan so the refusal
            # exercises preparation semantics, not merely a stale plan hash.
            ws.write(plan,plan_text.replace("signature: fixture surface","signature: >-"))
            try:
                malformed_scope=save(folder+"malformed-preparation-scope.json",make_scope_check(
                    root,workflow,plan,policy["sha256"],[source,verification]+knowledge_paths,
                    artifacts,[plan],staging))
                invalid=plan_check(root,state,{"scope_check":malformed_scope})
                self.assertTrue(any(f["code"]=="preparation_declaration_invalid" for f in invalid["findings"]))
                self.assertNotIn("contract",invalid)
            finally:
                ws.write(plan,plan_text)
        if active_v6 and lifecycle:
            # W05d: attempt to smuggle an authoritative read-only plan input
            # into the checked mutable union. This runs at the real scope
            # builder before semantic approval, including B4 registration.
            for protected_slot in ("spec","tasks","verification_plan"):
                protected_path=artifacts[protected_slot]
                with self.subTest(protected_slot=protected_slot),self.assertRaisesRegex(
                        CheckError,"Protected planning artifact is a read-only reference"):
                    make_scope_check(root,workflow,plan,policy["sha256"],
                        [source,verification]+knowledge_paths+[protected_path],
                        artifacts,[plan],staging,registration=registration)
        # Remediation may revise the exact tasks control only if it was
        # already pinned as a planning control at original approval.
        plan_controls=[plan]+([artifacts["tasks"]] if planning_trace and (remediation_units or verification_reapproval) else [])
        scope = save(folder+"scope.json", make_scope_check(root, workflow, plan, policy["sha256"],
                     [source, verification]+staged_sources+knowledge_paths,
                     artifacts, plan_controls, staging,registration=registration))
        semantic = plan_check(root, state, {"scope_check": scope})
        self.assertEqual(semantic["outcome"], semantic_outcome)
        if planning_trace:
            trace=semantic["planning_trace"]
            self.assertEqual(trace["contract"],"knowledge-planning-trace/v1")
            self.assertEqual(set(trace["sources"]),{"spec","implementation_plan","tasks","verification_plan"})
            self.assertTrue(all(not (root/pair["snapshot"]["ref"]).exists() for pair in trace["sources"].values()))
            spec_path=root/artifacts["spec"]
            original_spec=spec_path.read_bytes()
            try:
                spec_path.write_bytes(original_spec.replace(b'"regression_only"',b'"change_required"'))
                refused=plan_check(root,state,{"scope_check":scope})
                self.assertEqual(refused["outcome"],"failed")
                self.assertTrue(any(f["code"]=="planning_trace_invalid" for f in refused["findings"]))
                if not trace_units and not protected_delivery:
                    # Actual CLI returned-finding path, not just a unit projection.
                    request_ref=save(folder+"w05e-trace-preflight.json",{"scope_check":scope})
                    state_bytes=(root/state_ref).read_bytes()
                    proc=subprocess.run([sys.executable,str(REPO_ROOT/".agents/scripts/knowledge_runtime.py"),
                        "--root",str(root),"--state",state_ref,"--phase","core-request-preflight",
                        "--preflight-operation","activation-plan","--core-request",request_ref["ref"],
                        "--expected-state-sha256",sha256(state_bytes)],cwd=root,capture_output=True,text=True,encoding="utf-8")
                    self.assertEqual(proc.returncode,1,proc.stdout+proc.stderr)
                    refusal=json.loads(proc.stdout)
                    self.assertEqual(refusal["findings"],refused["findings"])
                    self.assertEqual(refusal["operation_outcome"]["action"],"correct_planning_trace")
                    self.assertEqual(refusal["operation_outcome"]["recovery_disposition"],"targeted_correction")
                    info=refusal["diagnostics"][0]
                    self.assertEqual(info["code"],"planning_trace_invalid")
                    self.assertEqual(info["operation"],"activation-plan")
                    self.assertFalse(info["retry_safe"])
                    self.assertFalse(info["transition_authorized"])
                    self.assertFalse(refusal["state_mutated"])
                    self.assertEqual((root/state_ref).read_bytes(),state_bytes)
            finally:
                spec_path.write_bytes(original_spec)
            self.assertEqual(plan_check(root,state,{"scope_check":scope}),semantic)
            if trace_units:
                plan_path=root/plan
                original_plan=plan_path.read_bytes()
                try:
                    plan_path.write_bytes(original_plan.replace(b"change_ids: [CHG-001]",b"change_ids: [CHG-999]"))
                    wrong_scope=save(folder+"wrong-trace-unit-scope.json",make_scope_check(
                        root,workflow,plan,policy["sha256"],[source,verification],artifacts,[plan],staging))
                    wrong=plan_check(root,state,{"scope_check":wrong_scope})
                    self.assertEqual(wrong["outcome"],"failed")
                    self.assertTrue(any(f["code"]=="planning_trace_invalid" for f in wrong["findings"]),wrong)
                finally:
                    plan_path.write_bytes(original_plan)
                self.assertEqual(plan_check(root,state,{"scope_check":scope}),semantic)
        checked = save(folder+"plan-check.json", semantic)
        if active_v6:
            source_state=state["current_state"]
            edge=next(e for e in model(root,name)[1] if e[0]==source_state and e[3]=="PLAN_REVIEW")
            if supplied_plan:
                self.assertEqual(edge[1],"provided_plan_ready")
            decision_value={"contract":"orchestrator-transition-decision/v1","workflow_id":workflow,
                "from_state":source_state,"event":edge[1],"to_state":"PLAN_REVIEW","guard":edge[2],
                "rationale":"fixture reviewed scope and declaration","evidence":[checked]}
            before=save(state_ref,state)
            missing=save(folder+"missing-plan-check.json",decision_value)
            with self.assertRaisesRegex(CheckError,"preapproval plan check"):
                publish_transition(root,state_ref,before["sha256"],{"event":edge[1],"target":"PLAN_REVIEW","decision":missing})
            decision_value["plan_check"]=checked
            from knowledge_transition import build_decision
            fields={key:decision_value[key] for key in ("rationale","evidence","plan_check")}
            self.assertEqual(build_decision(root,state,edge[1],"PLAN_REVIEW",fields),decision_value)
            with self.assertRaisesRegex(CheckError,"preapproval plan check"):
                build_decision(root,state,edge[1],"PLAN_REVIEW",{key:value for key,value in fields.items() if key!="plan_check"})
            decision=save(folder+"plan-review-entry.json",decision_value)
            publish_transition(root,state_ref,before["sha256"],{"event":edge[1],"target":"PLAN_REVIEW","decision":decision})
            state=json.loads((root/state_ref).read_text(encoding="utf-8"))
            updated=copy.deepcopy(state)
            updated["approval"].update(approved,required=True)
            before=save(state_ref,state)
            publish_transition(root,state_ref,before["sha256"],{"candidate":save(folder+"ordinary-approval.json",updated)},update=True)
            state=json.loads((root/state_ref).read_text(encoding="utf-8"))
        baseline = save(folder+"aggregate.json", capture_v2_baseline(root))
        req = {"plan_check": checked, "baseline": baseline}
        if active_v6:
            substitute=save(folder+"substitute-plan-check.json",semantic)
            with self.assertRaisesRegex(CheckError,"exact plan check presented"):
                bind_checked(root,state,{**req,"plan_check":substitute})
        if planning_trace:
            # A different but structurally valid graph cannot reuse review.
            spec_path.write_bytes(original_spec.replace(b'"regression_only"',b'"unchanged"'))
            try:
                with self.assertRaisesRegex(CheckError,"Semantic plan receipt is stale"):
                    bind_checked(root,state,req)
            finally:
                spec_path.write_bytes(original_spec)
        intent = bind_checked(root, state, req)
        self.assertEqual(intent["outcome"], intent_outcome)
        req["intent"] = save(folder+"intent.json", intent["knowledge_intent"])
        state_ref = f".agents/orchestration/runtime/{workflow}.json"
        original = save(state_ref, state)
        result = publish_update(root, state_ref, original["sha256"], "bind", req)
        self.assertFalse(result["transition_authorized"])
        persisted = json.loads((root / state_ref).read_text(encoding="utf-8"))
        self.assertEqual(persisted["current_state"], "PLAN_REVIEW")
        self.assertEqual(context(root, persisted)[1], intent["knowledge_intent"])
        if planning_trace:
            for pair in trace["sources"].values():
                self.assertEqual((root/pair["snapshot"]["ref"]).read_bytes(),
                                 (root/pair["original"]["ref"]).read_bytes())
            spec_path.write_bytes(original_spec.replace(b'"regression_only"',b'"unchanged"'))
            try:
                with self.assertRaisesRegex(CheckError,"Live planning trace differs"):
                    context(root,persisted)
            finally:
                spec_path.write_bytes(original_spec)
        stages = [
            ("PREPARE_CODEBASE", "implementer", "implementer.prepare", "codebase_prepared", "preparation_blocked"),
            ("PRE_IMPLEMENT_TESTING", "tester", "tester.pre", "baseline_ready", "pre_testing_blocked"),
            ("IMPLEMENTATION", "implementer", "implementer.change", "fix_ready" if name=="wf_bug_resolving" else "implementation_ready", "compile_failed"),
            ("REMEDIATION", "implementer", "implementer.change", "remediation_ready", "compile_failed"),
            ("TESTING", "tester", "tester.verify", "tests_passed", "testing_blocked"),
            ("CODE_REVIEW", "code_reviewer", "reviewer.review", "review_accepted", "blocked"),
        ]
        if not lifecycle:
            persisted.update(status="running", history=[], metadata={"raw_context": {"agent_outputs": []}})
        if not active_v6:
            persisted["execution"]["review_cycle"] = 1
        previous = "PLAN_REVIEW"
        def advance(event,target,completion=None,advisor_check=None,revision_decision=None,recovery_resolution=None,admission_refusal=None,cancel_confirmation=None,operational_blocker=None,*,probe_stale_aggregate=False):
            nonlocal persisted
            source_state=persisted["current_state"]
            _,edges=model(root,name)
            edge=next(e for e in edges if (e[0],e[1],e[3])==(source_state,event,target))
            # Fixture orchestrator decision, not an authenticated user event.
            decision_value={
                "contract":"orchestrator-transition-decision/v1","workflow_id":workflow,
                "from_state":source_state,"event":event,"to_state":target,"guard":edge[2],
                "rationale":"fixture ordinary evaluation","evidence":[checked],
                "approval_ref":persisted["approval"].get("remediation_approval_ref") if source_state=="REMEDIATION_APPROVAL" else persisted["approval"].get("knowledge_approval_ref")}
            if target=="PLAN_REVIEW":
                decision_value["plan_check"]=checked
            if (protected_delivery or closure_unindexed=="default") and source_state in ("PREPARE_CODEBASE","PRE_IMPLEMENT_TESTING","IMPLEMENTATION","TESTING","REMEDIATION","CODE_REVIEW") and recovery_resolution is None:
                refs=persisted["execution"]["project_knowledge"]["boundary_history"]
                if refs:
                    selected=json.loads((root/refs[-1]["ref"]).read_text(encoding="utf-8"))
                    if selected.get("result_candidate") or (closure_unindexed=="default" and selected.get("finalization_journal")):
                        decision_value["evidence"].extend(selected[field] for field in ("return","acceptance","diagnostic"))
            if recovery_resolution is not None:
                decision_value["recovery_resolution"]=recovery_resolution
                decision_value["evidence"].append(recovery_resolution)
            if admission_refusal is not None:
                decision_value["admission_refusal"]=admission_refusal
                decision_value["evidence"].append(admission_refusal)
            if operational_blocker is not None:
                decision_value["operational_blocker"]=operational_blocker
                decision_value["evidence"].extend([operational_blocker,
                    json.loads((root/operational_blocker["ref"]).read_bytes())["diagnostic"]])
            if cancel_confirmation is not None:
                decision_value["cancel_confirmation"]=cancel_confirmation
                decision_value["evidence"].append(cancel_confirmation)
            if advisor_check is not None:
                check=save(folder+"advisor-check.json",advisor_check)
                decision_value.update(advisor_check=check,advisor_concern_ids=advisor_check["outstanding"])
                decision_value["evidence"].append(check)
            decision=revision_decision or save(folder+f"decision-{len(persisted['history'])+1}.json",decision_value)
            request={"event":event,"target":target,"decision":decision}
            if completion is not None:
                request["completion"]=completion
            before=save(state_ref,persisted)
            if active_v6 and event=="approved" and source_state in ("PLAN_REVIEW","REMEDIATION_APPROVAL"):
                from knowledge_transition import build_decision
                fields={key:decision_value[key] for key in ("rationale","evidence","approval_ref")}
                self.assertEqual(build_decision(root,persisted,event,target,fields),decision_value)
                for value in (checked,None):
                    with self.assertRaisesRegex(CheckError,"permitted only on entry"):
                        build_decision(root,persisted,event,target,{**fields,"plan_check":value})
                    bad=save(folder+"extra-plan-check.json",{**decision_value,"plan_check":value})
                    with self.assertRaisesRegex(CheckError,"permitted only on entry"):
                        publish_transition(root,state_ref,before["sha256"],{**request,"decision":bad})
                    self.assertEqual(sha256((root/state_ref).read_bytes()),before["sha256"])
            if active_v6 and target=="COMPLETED":
                misplaced=save(folder+"misplaced-completion.json",{**decision_value,"completion":completion})
                with self.assertRaisesRegex(CheckError,"belongs to the transition request"):
                    publish_transition(root,state_ref,before["sha256"],{**request,"decision":misplaced})
                self.assertEqual(sha256((root/state_ref).read_bytes()),before["sha256"])
                bad={key:value for key,value in request.items() if key!="completion"}
                with self.assertRaises(CheckError) as caught:
                    publish_transition(root,state_ref,before["sha256"],bad)
                self.assertEqual(caught.exception.code,"request_field_required")
                self.assertEqual(caught.exception.path,"$.completion")
                self.assertEqual(sha256((root/state_ref).read_bytes()),before["sha256"])
            if (full_matrix or logical_staging=="same_side") and source_state=="IMPLEMENTATION" and event=="implementation_ready":
                if probe_stale_aggregate:
                    self.assertEqual(logical_staging,"same_side")
                    # CR-CAND-01 / RT-32: inject drift only after the
                    # actual aggregate gate and candidate state staging.
                    # The real publisher must refuse without committing
                    # state or history; then the normal lost-ack test runs.
                    from knowledge_transition import _temporary as stage_transition
                    accepted_path=root/expanded_source
                    original_source=accepted_path.read_bytes()
                    original_state=(root/state_ref).read_bytes()
                    self.assertEqual(sha256(original_state),before["sha256"])
                    injected=[]
                    def drift_after_stage(parent,raw):
                        staged=stage_transition(parent,raw)
                        accepted_path.write_bytes(original_source+b"# RT32 injected stale unit\n")
                        injected.append(True)
                        return staged
                    refusal=None
                    try:
                        with patch("knowledge_transition._temporary",side_effect=drift_after_stage):
                            try:
                                publish_transition(root,state_ref,before["sha256"],request)
                            except CheckError as error:
                                refusal=error
                        self.assertEqual(injected,[True],str(refusal))
                        observed_state=(root/state_ref).read_bytes()
                        observed=json.loads(observed_state)
                        self.assertTrue(observed_state==original_state,
                            f"CR-CAND-01: state changed to {observed['current_state']}; "
                            f"history delta={len(observed['history'])-len(persisted['history'])}")
                        self.assertIsNotNone(refusal,"CR-CAND-01: missing stale evidence refusal")
                        self.assertRegex(str(refusal),"Accepted execution unit evidence is stale")
                    finally:
                        accepted_path.write_bytes(original_source)
                # RT-32: successful stage CAS with lost acknowledgement.
                # Reload and inspect the persisted transition; do not rebase
                # and publish a second event.
                with patch("knowledge_transition._sync_dir",side_effect=OSError("stage post-CAS fault")):
                    with self.assertRaisesRegex(OSError,"stage post-CAS fault"):
                        publish_transition(root,state_ref,before["sha256"],request)
                observed=(root/state_ref).read_bytes()
                published=json.loads(observed)
                self.assertEqual(published["current_state"],target)
                self.assertEqual(len(published["history"]),len(persisted["history"])+1)
                self.assertEqual(published["history"][-1]["ordinary_decision"],request["decision"])
                for digest in (before["sha256"],sha256(observed)):
                    with self.assertRaises(CheckError):
                        publish_transition(root,state_ref,digest,request)
                    self.assertEqual((root/state_ref).read_bytes(),observed)
                persisted=published
                return
            else:
                result=publish_transition(root,state_ref,before["sha256"],request)
            self.assertEqual(result["publication_status"],"committed")
            self.assertEqual(result["state_sha256"],sha256((root/state_ref).read_bytes()))
            self.assertFalse(result["transition_authorized"])
            persisted=json.loads((root/state_ref).read_text(encoding="utf-8"))
            self.assertEqual(persisted["current_state"],target)
        def rebind(*, expanded=False):
            nonlocal persisted, req, checked, intent
            previous=req["intent"]
            migration_step=len(persisted["execution"]["project_knowledge"]["intent_provenance"])
            pre_migrating=bool(capture_pre_revision and not expanded)
            suffix="-"+str(migration_step) if capture_pre_revision else ""
            prior_check=req["plan_check"]
            paths=[source,verification]+staged_sources+knowledge_paths+([remediation_source] if expanded else [])
            registration=None
            revised_text=plan_text+"\n# Revised fixture plan\n"
            if pre_migrating:
                revised_text=revised_text.replace("change_ids: [CHG-001]",
                                                  f"change_ids: [CHG-{100-migration_step:03d}]")
            elif capture_pre_revision and expanded:
                revised_text=(root/plan).read_text(encoding="utf-8")+"\n# Settled remediation revision\n"
            elif unit_revision:
                revised_text=revised_text.replace("unit_id: TASK-001",
                    "unit_id: UNIT-002" if planning_trace else "unit_id: TASK-002")
            if expanded and capture=="no-capture":
                revised_text=revised_text.replace(f"paths: [{source}, {verification}]",
                    f"paths: [{source}, {verification}, {expanded_source}]")
            if expanded and planning_trace:
                self.assertTrue(remediation_units)
                # Preserve the existing trace, adding a new CHG and TASK
                # for the newly approved remediation-only path.
                old_change={"id":"CHG-001","action":"modify","requirement_refs":["REQ-001"],"paths":[source]}
                new_change={"id":"CHG-002","action":"modify","requirement_refs":["REQ-001"],"paths":[expanded_source]}
                original_trace=trace_doc({"change_map":[old_change]})
                self.assertIn(original_trace,revised_text)
                revised_text=revised_text.replace(original_trace,trace_doc({"change_map":[old_change,new_change]}))
                task_ref=persisted["artifacts"]["tasks"]
                original_tasks=(root/task_ref).read_bytes()
                from knowledge_plan_trace import declaration
                task_data=declaration(original_tasks,"tasks")
                task_data["tasks"].append({"id":"TASK-004","state":"REMEDIATION","role":"implementer",
                    "paths":[expanded_source],"change_refs":["CHG-002"],"verification_refs":[],"pre_obligation_refs":[]})
                ws.write(task_ref,trace_doc({"tasks":task_data["tasks"]}))
            ws.write(plan,revised_text)
            revision_request={}
            revised_controls=list(plan_controls)
            if verification_reapproval:
                import difflib
                import stat
                from knowledge_plan_trace import declaration
                from knowledge_core import pointer as revision_pointer
                vp=persisted["artifacts"]["verification_plan"]
                prior=revision_pointer(root,workflow,req["plan_check"])
                original=prior["verification_revision_identity"]
                old_raw=(root/vp).read_bytes()
                old_vp=declaration(old_raw,"verification_plan")["verification_plan"]
                new_vp=copy.deepcopy(old_vp)
                new_vp["cases"].append({"id":"VP-002","mandatory":False,"requirement_refs":["REQ-002"]})
                new_raw=trace_doc({"verification_plan":new_vp}).encode("utf-8")
                (root/vp).write_bytes(new_raw)
                # Extend the accountable POST task, never alter the protected
                # PRE observation/case or its approved mapping.
                task_path=persisted["artifacts"]["tasks"]
                task_data=declaration((root/task_path).read_bytes(),"tasks")
                next(row for row in task_data["tasks"] if row["id"]=="TASK-003")["verification_refs"].append("VP-002")
                ws.write(task_path,trace_doc({"tasks":task_data["tasks"]}))
                def projection_ref(label,raw,graph):
                    return save(folder+label+".json",{"source":{"path":vp,"sha256":sha256(raw)},
                        "verification_plan":graph})
                proposed_ref=folder+"vp-revision-proposed.bin"
                (root/proposed_ref).write_bytes(new_raw)
                diff="".join(difflib.unified_diff(old_raw.decode("utf-8-sig").splitlines(keepends=True),
                    new_raw.decode("utf-8-sig").splitlines(keepends=True),fromfile=vp+" (before)",tofile=vp+" (after)"))
                proposal={"contract":"knowledge-verification-revision/v1","workflow_id":workflow,
                    "prior_intent":previous,"prior_plan_check":req["plan_check"],"path":vp,
                    "original":original["snapshot"],"proposed":{"ref":proposed_ref,"sha256":sha256(new_raw)},
                    "mode":stat.S_IMODE((root/vp).stat().st_mode),"diff_digest":sha256(diff.encode("utf-8")),
                    "before_projection":projection_ref("vp-revision-before",old_raw,old_vp),
                    "after_projection":projection_ref("vp-revision-after",new_raw,new_vp)}
                draft=save(folder+"vp-revision-draft.json",{**proposal,"approval":None})
                before=(root/state_ref).read_bytes()
                preview=plan_check(root,persisted,{"scope_check":prior["scope_check"],"verification_revision":draft})
                self.assertEqual(preview["outcome"],"verification_revision_approval_required")
                self.assertEqual(preview["verification_revision"]["added"],["VP-002"])
                self.assertFalse(preview["transition_authorized"])
                self.assertEqual((root/state_ref).read_bytes(),before)
                def approve_revision(label,value):
                    approval=save(folder+label+"-approval.json",{
                        "contract":"knowledge-verification-revision-approval/v1",
                        "confirmed":True,"approval_ref":"user-approval:fixture-"+label,"proposal":value})
                    return save(folder+label+".json",{**value,"approval":approval})
                approved_revision=approve_revision("vp-revision",proposal)
                forged=copy.deepcopy(new_vp)
                forged["cases"][0]["mandatory"]=False
                forged_revision=approve_revision("vp-forged-projection",{**proposal,
                    "after_projection":projection_ref("vp-forged-after",new_raw,forged)})
                revised_controls.append(vp)
                with self.assertRaisesRegex(CheckError,"projection differs from authoritative versioned verification rows"):
                    make_scope_check(root,workflow,plan,policy["sha256"],paths,persisted["artifacts"],
                        revised_controls,None,verification_revision=forged_revision,revision_state=persisted)
                self.assertEqual((root/state_ref).read_bytes(),before)
                revision_request={"verification_revision":approved_revision}
            scope=save(folder+"revised-scope"+suffix+".json",make_scope_check(root,workflow,plan,policy["sha256"],
                paths,persisted["artifacts"],revised_controls,staging if pre_migrating else None,registration=registration,
                verification_revision=revision_request.get("verification_revision"),revision_state=persisted))
            semantic=plan_check(root,persisted,{"scope_check":scope,**revision_request})
            self.assertEqual(semantic["outcome"],semantic_outcome,semantic)
            if verification_reapproval:
                self.assertEqual(semantic["verification_revision"]["added"],["VP-002"])
                self.assertEqual(semantic["verification_revision"]["removed"],[])
                self.assertEqual(semantic["verification_revision"]["changed"],[])
                self.assertEqual(semantic["verification_revision"]["evidence"],approved_revision)
            if expanded and (remediation_units or capture_post_revision):
                from knowledge_execution_units import POST_UNIT_REVISION_CONTRACT
                proof=semantic["unit_revision"]
                self.assertEqual(proof["contract"],POST_UNIT_REVISION_CONTRACT)
                self.assertEqual(proof["previous_intent"],previous)
                self.assertEqual(proof["projection_digest"],proof["prior_projection_digest"])
                self.assertEqual(set(proof["aggregate"]["unit_receipts"]),
                                 ({"TASK-001","TASK-002","TASK-003"} if logical_staging=="skip_frontier"
                                  else {"TASK-001","TASK-002"}) if capture_post_revision else {"TASK-001"})
                if capture_post_revision:
                    self.assertEqual(proof["settled_capture"]["fulfilled_docs"],[doc])
                    self.assertTrue(proof["aggregate"]["knowledge_writer_receipt"])
                original=(root/plan).read_bytes()
                before=(root/state_ref).read_bytes()
                try:
                    first_change=(f"CHG-{101-migration_step:03d}" if capture_pre_revision else "CHG-001")
                    changed=original.replace(f"change_ids: [{first_change}]".encode(),b"change_ids: [CHG-097]")
                    self.assertNotEqual(changed,original)
                    (root/plan).write_bytes(changed)
                    wrong_scope=save(folder+"wrong-remediation-unit-scope.json",make_scope_check(
                        root,workflow,plan,policy["sha256"],paths,persisted["artifacts"],plan_controls,None))
                    wrong=plan_check(root,persisted,{"scope_check":wrong_scope})
                    self.assertEqual(wrong["outcome"],"failed",wrong)
                    self.assertIn("execution_unit_revision_unsupported",[f["code"] for f in wrong["findings"]])
                    self.assertEqual((root/state_ref).read_bytes(),before)
                finally:
                    (root/plan).write_bytes(original)
                self.assertEqual(plan_check(root,persisted,{"scope_check":scope}),semantic)
                if planning_trace:
                    # A structurally valid trace that rewrites the old CHG
                    # action under the new approval must still refuse.
                    try:
                        changed=original.replace(b'"action": "modify"',b'"action": "create"',1)
                        self.assertNotEqual(changed,original)
                        (root/plan).write_bytes(changed)
                        changed_scope=save(folder+"rewritten-completed-trace-scope.json",make_scope_check(
                            root,workflow,plan,policy["sha256"],paths,persisted["artifacts"],plan_controls,None))
                        refused=plan_check(root,persisted,{"scope_check":changed_scope})
                        self.assertEqual(refused["outcome"],"failed",refused)
                        self.assertTrue(any(f["code"]=="planning_trace_invalid" and
                            "cannot rewrite completed trace ownership" in f["detail"] for f in refused["findings"]),refused)
                        self.assertEqual((root/state_ref).read_bytes(),before)
                    finally:
                        (root/plan).write_bytes(original)
                    self.assertEqual(plan_check(root,persisted,{"scope_check":scope}),semantic)
                from knowledge_core import closed, pointer
                from knowledge_execution_units import post_unit_revision
                k=persisted["execution"]["project_knowledge"]
                prior_plan_ref=k["plan_check"]
                prior_intent=pointer(root,workflow,previous)
                prior_plan=pointer(root,workflow,prior_plan_ref)
                revised_scope=pointer(root,workflow,scope)
                records=closed(root,workflow,k)
                def retained_revision():
                    return post_unit_revision(root,persisted,previous,prior_plan_ref,
                        prior_intent,prior_plan,semantic,revised_scope,records,
                        entry=len(persisted["history"]))
                self.assertEqual(retained_revision(),proof)
                source_path=root/source
                original_source=source_path.read_bytes()
                try:
                    source_path.write_bytes(original_source+b"\n# stale unit bytes\n")
                    # The aggregate binder refuses the unreconciled delta
                    # before the unit-specific freshness check is reached.
                    with self.assertRaises(CheckError) as caught:
                        plan_check(root,persisted,{"scope_check":scope})
                    self.assertEqual(caught.exception.code,"revision_unreconciled_delta")
                    # Independently verify the narrower retained-unit guard,
                    # without disabling or mocking the earlier binder.
                    with self.assertRaisesRegex(CheckError,"snapshot is stale"):
                        retained_revision()
                    self.assertEqual((root/state_ref).read_bytes(),before)
                finally:
                    source_path.write_bytes(original_source)
                self.assertEqual(retained_revision(),proof)
                self.assertEqual(plan_check(root,persisted,{"scope_check":scope}),semantic)
            checked=save(folder+"revised-plan-check"+suffix+".json",semantic)
            req={"plan_check":checked,"baseline":baseline}
            if expanded and active_v6:
                approved=copy.deepcopy(persisted)
                approved["approval"].update(remediation_status="approved",requested_remediation_scope=[remediation_source],
                    approved_remediation_scope=[remediation_source],remediation_approval_ref="fixture-remediation-approval",
                    knowledge_approval_ref="fixture-remediation-approval")
                with self.assertRaisesRegex(CheckError,"previously presented plan check"):
                    ordinary_update(approved,"missing-remediation-plan-check")
                simultaneous=copy.deepcopy(approved)
                simultaneous["approval"]["remediation_plan_check"]=checked
                with self.assertRaisesRegex(CheckError,"while approval is pending"):
                    ordinary_update(simultaneous,"simultaneous-remediation-approval")
                presented=copy.deepcopy(persisted)
                presented["approval"]["requested_remediation_scope"]=[remediation_source]
                presented["approval"]["remediation_plan_check"]=checked
                ordinary_update(presented,"presented-remediation-plan")
                approved["approval"]["remediation_plan_check"]=checked
                ordinary_update(approved,"checked-remediation-approval")
                substitute=save(folder+"substitute-remediation-check.json",semantic)
                with self.assertRaisesRegex(CheckError,"exact presented plan check"):
                    bind_checked(root,persisted,{**req,"plan_check":substitute})
            if unit_revision and not expanded:
                self.assertIn("unit_revision",semantic)
                proof=semantic["unit_revision"]
                self.assertEqual(proof["previous_intent"],previous)
                self.assertNotEqual(proof["prior_projection_digest"],proof["projection_digest"])
                if pre_migrating:
                    anchor=proof["logical_debt_migration"]
                    self.assertTrue(anchor["pending"])
                    self.assertEqual(anchor["fulfilled_docs"],[])
                    if migration_step>1:
                        old_proof=json.loads((root/prior_check["ref"]).read_bytes())["unit_revision"]
                        self.assertEqual(proof["previous_migration_digest"],canonical_digest(old_proof))
                        self.assertGreater(proof["closed_count"],old_proof["closed_count"])
                    else:
                        self.assertNotIn("previous_migration_digest",proof)
                advance("plan_ready","PLAN_REVIEW")
                stale_approval=copy.deepcopy(persisted)
                stale_approval["approval"].update(status="approved",required=True,
                    knowledge_approval_ref=json.loads((root/previous["ref"]).read_bytes())["approval_ref"])
                with self.assertRaisesRegex(CheckError,"new explicit approval"):
                    bind_checked(root,stale_approval,req)
                approved=copy.deepcopy(persisted)
                approved["approval"].update(status="approved",required=True,
                    knowledge_approval_ref="fixture-unit-reapproval"+suffix)
                ordinary_update(approved,"unit-reapproval"+suffix)
            if not expanded and not unit_revision:
                # Without an exact ordinary revision decision, both legacy
                # and traced plans must reject reuse of the prior approval.
                # The trace guard runs before the legacy binder.
                before=(root/state_ref).read_bytes()
                if planning_trace:
                    with self.assertRaisesRegex(CheckError,"Same approval cannot change approved planning trace") as denied:
                        bind_checked(root,persisted,req)
                    self.assertEqual(denied.exception.code,"planning_trace_invalid")
                else:
                    with self.assertRaisesRegex(CheckError,"requires new explicit approval"):
                        bind_checked(root,persisted,req)
                self.assertEqual((root/state_ref).read_bytes(),before)
                edge=next(e for e in model(root,name)[1] if
                          (e[0],e[1],e[3])==(persisted["current_state"],"plan_revision_ready","PRE_IMPLEMENT_TESTING"))
                revision_value={"contract":"orchestrator-transition-decision/v1","workflow_id":workflow,
                    "from_state":persisted["current_state"],"event":"plan_revision_ready",
                    "to_state":"PRE_IMPLEMENT_TESTING","guard":edge[2],"entry_sequence":len(persisted["history"]),
                    "approval_ref":persisted["approval"]["knowledge_approval_ref"],
                    "rationale":"fixture same approved behavior, public contract and scope; no preparation",
                    "evidence":[previous,checked,persisted["execution"]["project_knowledge"]["boundary_history"][-1],
                                persisted["history"][-1]["ordinary_decision"]]}
                stale=save(folder+"stale-revision-decision.json",{**revision_value,"entry_sequence":0})
                with self.assertRaisesRegex(CheckError,"exact ordinary revision decision"):
                    bind_checked(root,persisted,{**req,"revision_decision":stale})
                req["revision_decision"]=save(folder+"direct-revision-decision.json",revision_value)
                if planning_trace:
                    # A valid alternate normalized change graph within the same
                    # writable paths still needs a new ordinary approval.
                    original=(root/plan).read_bytes()
                    before=(root/state_ref).read_bytes()
                    try:
                        changed=original.replace(b'"action": "modify"',b'"action": "create"')
                        self.assertNotEqual(changed,original)
                        (root/plan).write_bytes(changed)
                        alternate_scope=save(folder+"alternate-trace-scope.json",make_scope_check(
                            root,workflow,plan,policy["sha256"],paths,persisted["artifacts"],[plan],None))
                        alternate=plan_check(root,persisted,{"scope_check":alternate_scope})
                        self.assertEqual(alternate["outcome"],"not_enabled",alternate)
                        self.assertNotEqual(alternate["planning_trace"]["graph_digest"],
                                            semantic["planning_trace"]["graph_digest"])
                        alternate_check=save(folder+"alternate-trace-check.json",alternate)
                        alternate_decision=save(folder+"alternate-trace-decision.json",
                            {**revision_value,"evidence":[alternate_check if ref==checked else ref
                                                       for ref in revision_value["evidence"]]})
                        with self.assertRaisesRegex(CheckError,"Same approval cannot change approved planning trace") as denied:
                            bind_checked(root,persisted,{**req,"plan_check":alternate_check,
                                                       "revision_decision":alternate_decision})
                        self.assertEqual(denied.exception.code,"planning_trace_invalid")
                        self.assertEqual((root/state_ref).read_bytes(),before)
                    finally:
                        (root/plan).write_bytes(original)
                    self.assertEqual(plan_check(root,persisted,{"scope_check":scope}),semantic)
            if planning_trace:
                if expanded or verification_reapproval:
                    self.assertNotEqual(semantic["planning_trace"]["graph_digest"],trace["graph_digest"])
                    self.assertNotEqual(semantic["planning_trace"]["sources"]["tasks"]["snapshot"],
                                        trace["sources"]["tasks"]["snapshot"])
                else:
                    self.assertEqual(semantic["planning_trace"]["graph_digest"],trace["graph_digest"])
                self.assertNotEqual(semantic["planning_trace"]["sources"]["implementation_plan"]["snapshot"],
                                    trace["sources"]["implementation_plan"]["snapshot"])
            intent=bind_checked(root,persisted,req)
            self.assertEqual(intent["outcome"],intent_outcome)
            self.assertEqual(intent["knowledge_intent"]["previous_intent_digest"],previous["sha256"])
            req["intent"]=save(folder+"revised-intent"+suffix+".json",intent["knowledge_intent"])
            before=save(state_ref,persisted)
            publish_update(root,state_ref,before["sha256"],"bind",req)
            persisted=json.loads((root/state_ref).read_text(encoding="utf-8"))
            self.assertEqual(context(root,persisted)[1],intent["knowledge_intent"])
            if pre_migrating:
                self.assertEqual(intent["knowledge_intent"]["staging_schedule"],
                                 json.loads((root/staging).read_bytes()))
                self.assertEqual(intent["knowledge_intent"]["previous_result_digest"],proof["previous_result"]["sha256"])
                from knowledge_staging_schedule import logical_migration,validate_migration,verify_migration_preflight
                anchor=validate_migration(intent["knowledge_intent"],intent["knowledge_intent"]["staging_schedule"],
                                          logical_migration(semantic))
                from knowledge_core import reconcile
                k=persisted["execution"]["project_knowledge"]
                observed=reconcile(root,workflow,k,intent["knowledge_intent"],"preflight",state=persisted)
                verify_migration_preflight(anchor,observed)
                with self.assertRaises(CheckError):
                    verify_migration_preflight(anchor,{**observed,"pending":[]})
                forged=copy.deepcopy(semantic["unit_revision"])
                forged["previous_result"]["sha256"]="0"*64
                with self.assertRaises(CheckError):
                    validate_migration(intent["knowledge_intent"],intent["knowledge_intent"]["staging_schedule"],forged)
                from knowledge_staging_schedule import verify_migration_baseline
                from check_knowledge_targets import scope_matches_intent
                controls=scope_matches_intent(root,intent["knowledge_intent"],current=True)["controls"]
                current=capture_v2_baseline(root,controls=controls)
                verify_migration_baseline(anchor,observed,current,intent["knowledge_intent"])
                with self.assertRaises(CheckError):
                    verify_migration_baseline({**anchor,"snapshot_digest":"0"*64},observed,current,intent["knowledge_intent"])
            if expanded and (remediation_units or capture_post_revision):
                self.assertEqual(intent["knowledge_intent"]["baseline_digest"],baseline["sha256"])
                self.assertEqual(intent["knowledge_intent"]["previous_result_digest"],proof["previous_result"]["sha256"])
                if capture_post_revision:
                    self.assertIsNone(intent["knowledge_intent"]["staging_schedule"])
                    self.assertEqual(intent["knowledge_intent"]["fulfilled_docs"],[doc])
                    self.assertEqual(intent["knowledge_intent"]["declaration"],prior_intent["declaration"])
                    from knowledge_execution_units import verify_post_unit_intent
                    forged=copy.deepcopy(intent["knowledge_intent"])
                    forged["fulfilled_docs"]=[]
                    with self.assertRaisesRegex(CheckError,"preserve fulfilled obligations"):
                        verify_post_unit_intent(prior_intent,forged,semantic)

        def ordinary_update(candidate,label):
            nonlocal persisted
            before=save(state_ref,persisted)
            publish_transition(root,state_ref,before["sha256"],{"candidate":save(folder+label+".json",candidate)},update=True)
            persisted=json.loads((root/state_ref).read_text(encoding="utf-8"))

        def stage_tool(action, *args, expected=0):
            scripts=REPO_ROOT/".agents/scripts"
            # Enable the staged writer only in an isolated fixture source copy.
            # Subprocesses cannot inherit a Python mock of the release switch.
            proc=subprocess.run([sys.executable,str(scripts/"tester_stage.py"),action,
                    "--root",str(root),"--workflow-id",workflow,*(() if active_v6 else ("--candidate-v6",)),*args],
                    capture_output=True,text=True,encoding="utf-8")
            self.assertEqual(proc.returncode,expected,proc.stdout+proc.stderr)
            return json.loads(proc.stdout)
        if lifecycle:
            rem_stage=next(stage for stage in stages if stage[0]=="REMEDIATION")
            test_stage=next(stage for stage in stages if stage[0]=="TESTING")
            review_stage=next(stage for stage in stages if stage[0]=="CODE_REVIEW")
            stages=[stage for stage in stages if stage[0]!="REMEDIATION" and (preparation or stage[0]!="PREPARE_CODEBASE")]
            if remediation:
                if not advisor_only:
                    stages[-1]=("CODE_REVIEW","code_reviewer","reviewer.review","findings_found","blocked")
                stages+=([rem_stage] if remediation=="production" else [])+[test_stage,review_stage]
            if harness_post_retry:
                idx=next(n for n,stage in enumerate(stages) if stage[0]=="TESTING")
                stages.insert(idx,("TESTING","tester","tester.verify","testing_blocked","testing_blocked"))
                if harness_post_retry=="exhausted":
                    stages[idx+1]=("TESTING","tester","tester.verify","testing_blocked","testing_blocked")
                    stages=stages[:idx+2]
            if resume:
                idx=next(n for n,stage in enumerate(stages) if stage[0]=="IMPLEMENTATION")
                stages.insert(idx,("IMPLEMENTATION","implementer","implementer.change","blocked","compile_failed"))
            if revision:
                idx=next(n for n,stage in enumerate(stages) if stage[0]=="PRE_IMPLEMENT_TESTING")
                stages[idx:idx]=[("PRE_IMPLEMENT_TESTING","tester","tester.pre",
                    "spec_or_scope_change_required","pre_testing_blocked")] * (int(capture_pre_revision) or 1)
            before=save(state_ref,persisted)
            invalid=copy.deepcopy(persisted)
            invalid["current_state"]="IMPLEMENTATION"
            req_update={"candidate":save(folder+"invalid-update.json",invalid)}
            with self.assertRaisesRegex(CheckError,"cannot change"):
                publish_transition(root,state_ref,before["sha256"],req_update,update=True)
            self.assertEqual((root/state_ref).read_bytes(),canonical_bytes(persisted))
            for key in ("cycle","max_cycles"):
                invalid=copy.deepcopy(persisted)
                invalid["testing"][key]+=1
                with self.assertRaisesRegex(CheckError,"testing cycle or budget"):
                    publish_transition(root,state_ref,before["sha256"],{"candidate":save(folder+"invalid-budget-"+key+".json",invalid)},update=True)
            ordinary=copy.deepcopy(persisted)
            ordinary["metadata"]["additional_context"]["notes"].append("fixture ordinary update")
            req_update={"candidate":save(folder+"ordinary-update.json",ordinary)}
            result=publish_transition(root,state_ref,before["sha256"],req_update,update=True)
            self.assertEqual(result["outcome"],"ordinary_updated")
            persisted=json.loads((root/state_ref).read_text(encoding="utf-8"))
            advance("approved","PREPARE_CODEBASE" if preparation else "PRE_IMPLEMENT_TESTING")
        def harness_native(active, boundary, claim, action="write", action_path=None, *, late=False, terminal_status="completed", terminal=True):
            # Synthetic OMP session records; the actual capture parser and native
            # lifecycle checks run on the retained session bytes.
            did = boundary["dispatch_id"]
            session = ws.outside / (did + ".jsonl")
            transcript = NativeEvidenceFixture.transcript(action=action, action_path=action_path, late=late)
            gate = selected_gate(root, MODEL)
            transcript = transcript.replace(b".codex/AGENTS.md", gate.encode())
            session.write_bytes(transcript)
            session_sha = sha256(str(session.resolve()).encode())
            admission = save(lifecycle_ref(workflow,active,"admitted"), {
                "contract":"knowledge-core-native-admission/v1","workflow_id":workflow,
                "boundary":active,"claim":claim,"dispatch_id":did,"role":boundary["role"],
                "state":boundary["state"],"owner":owner,"tool_call_id":did,"index":0})
            started = save(lifecycle_ref(workflow,active,"started"), {
                "contract":"knowledge-core-native-start/v1","admission":admission,
                "child_id":did,"session_sha256":session_sha})
            if terminal:  # the sealed owner-retirement lane stops while the native child is still started
                save(lifecycle_ref(workflow,active,"terminal"),{
                    "contract":"knowledge-core-native-terminal/v1","admission":admission,
                    "started":started,"child_id":did,"session_sha256":session_sha,"status":terminal_status})
            if terminal_status!="completed" or not terminal:
                return None
            observed=capture_observation(root,workflow,active,session)
            self.assertEqual(observed["verdict"],"violated" if late else "evidenced",observed)
            if late:
                self.assertEqual(observed["reason"],"gate_read_after_work")
            return save(folder+did+"-context.json",observed)

        def native_transcript(action, action_path):
            transcript = NativeEvidenceFixture.transcript(action=action, action_path=action_path)
            return transcript.replace(b".codex/AGENTS.md", selected_gate(root, MODEL).encode())

        def guard_native(active, boundary, role, did, action, action_path, *, correction):
            # The native guard itself claims, admits, starts and completes the child (real publication CLI and
            # bridge); the fixture only supplies the session transcript the real capture parser then reads.
            session = ws.outside / (did + ".jsonl")
            session.write_bytes(native_transcript(action, action_path))
            args = dict(correction=correction is not None, role=role, boundary=active, call=did, child=did,
                        session=str(session.resolve()), status="completed",
                        phases=["lifecycle"] if correction else ["before", "lifecycle"])
            if correction:
                args.update(parentDispatch=correction[0], index=correction[1])
            else:
                args.update(dispatch=did)
            s_guard_run(root, s_session, **args)
            observed = capture_observation(root, workflow, active, session)
            self.assertEqual(observed["verdict"], "evidenced", observed)
            return save(folder+did+"-context.json", observed)

        def harness_correction(parent, parent_claim, parent_observation, artifact, corrected, original_bytes, *, ordinary=None, original=None, extra=None):
            nonlocal persisted
            import knowledge_return_correction as correction
            parent_did=parent["dispatch_id"]
            dispatch = save(folder+parent_did+"-correction-dispatch.json",{
                "dispatch_id":parent_did+"-c1","workflow_id":workflow,
                "agent":parent["role"],"current_state":parent["state"],"receipt_policy":"model-gate/v1",
                "agent_config":{"model":MODEL}})
            request={"dispatch":dispatch,"context_observation":parent_observation}
            if ordinary is not None:
                request.update(raw_return=original,ordinary_evidence=ordinary)
            if s_profile:
                # S admission: the exact current parent, head, mode and retained originals (no roots here).
                from knowledge_artifact_history import retain_bytes
                pk=persisted["execution"]["project_knowledge"]
                _,paths=correction.canonical_artifacts(persisted,parent,request)
                request["correction"]=save(folder+parent_did+"-s-request.json",{
                    "contract":correction.S_REQUEST,"workflow_id":workflow,"request_id":parent_did+"-s-c1",
                    "prior_head":pk.get("correction_head"),"parent_boundary":pk.get("outstanding_boundary") or pk.get("expected_review"),
                    "parent_claim":parent_claim,"intent_digest":parent["intent_digest"],"root_ids":[],"mode":"reviewer" if parent["role"]=="code_reviewer" else "default",
                    "originals":[{"original":{"ref":ref,"sha256":sha256((root/ref).read_bytes())},
                                  "snapshot":retain_bytes(root,workflow,(root/ref).read_bytes())} for ref in paths]})
            if parent["state"]=="PRE_IMPLEMENT_TESTING":
                before=(root/state_ref).read_bytes()
                refusal=stage_tool("close",expected=1)
                self.assertFalse(refusal["runtime_updated"])
                recovery=refusal["preseal_recovery"]
                self.assertEqual(recovery["action"],"inspect_s_correction" if s_profile else "inspect_harness_correction",recovery)
                self.assertEqual(recovery["claim"],parent_claim)
                self.assertEqual(recovery["dispatch_id"],parent_did)
                self.assertEqual(recovery["cycle_token"],persisted["execution"]["dispatch_return"]["cycle_token"])
                self.assertFalse(recovery["transition_authorized"])
                self.assertFalse(recovery["retry_safe"])
                self.assertEqual((root/state_ref).read_bytes(),before)
                self.assertEqual((root/recovery["originals"][0]["snapshot"]["ref"]).read_bytes(),original_bytes)
                request["preseal_originals"]=recovery["originals"]
                forged=copy.deepcopy(request)
                forged["preseal_originals"][0]["original"]["sha256"]="0"*64
                with self.assertRaisesRegex(CheckError,"retained failed-close originals"):
                    correction.prepare(root,persisted,forged)
            if extra:
                request.update(extra)
            proposal=correction.prepare(root,persisted,request)["boundary"]
            if "preseal_originals" in request:
                self.assertEqual(proposal["originals"],request["preseal_originals"])
            ptr=save(folder+parent_did+"-correction-boundary.json",proposal)
            def publish(operation, request):
                nonlocal persisted
                result=publish_update(root,state_ref,sha256((root/state_ref).read_bytes()),operation,request)
                persisted=json.loads((root/state_ref).read_bytes())
                return result
            self.assertEqual(publish("correction-arm",{"boundary":ptr})["outcome"],"correction_armed")
            if s_guard:
                if open_capture is not None:
                    open_capture("correction_armed", parent["state"], root, {
                        "role": parent["role"], "parentDispatch": parent_did, "index": 1, "boundary": ptr,
                        "child": proposal["dispatch_id"], "artifact": artifact, "corrected": _b64(corrected).decode(),
                        "successor": parent["role"]=="code_reviewer",
                        "transcript": _b64(native_transcript("read" if parent["role"]=="code_reviewer" else "write", artifact)).decode()})  # armed, unclaimed S correction
                    if s_correct == "CODE_REVIEW":
                        raise SNativeStop  # the guard test drives the rest; the fixture needs nothing after this point
                s_guard_run(root, s_session, correction=True, role=parent["role"], parentDispatch=parent_did, index=1,
                            boundary=ptr, call=proposal["dispatch_id"], phases=["before"])
                persisted=json.loads((root/state_ref).read_bytes())
                claim=persisted["execution"]["project_knowledge"]["correction_claim"]
            else:
                claim=save(folder+parent_did+"-correction-claim.json",{"contract":CLAIM,
                    "workflow_id":workflow,"boundary":ptr,"dispatch_id":proposal["dispatch_id"],
                    "intent_digest":proposal["intent_digest"]})
                self.assertEqual(publish("correction-claim",{"boundary":ptr,"claim":claim})["outcome"],"claimed")
            if parent["role"]=="tester":
                before=(root/state_ref).read_bytes()
                refusal=stage_tool("close",expected=2)
                self.assertFalse(refusal["runtime_updated"])
                self.assertEqual((root/state_ref).read_bytes(),before)
                self.assertIn("correction",str(refusal).lower())
            # A reviewer child is return-only; its corrected return is a new retained return (the successor).
            reviewer=parent["role"]=="code_reviewer"
            successor_ptr=retain_bytes(root,workflow,corrected) if reviewer else None
            if not reviewer:
                (root/artifact).write_bytes(corrected)
            if s_guard:
                observation=guard_native(ptr,proposal,parent["role"],proposal["dispatch_id"],"read" if parent["role"]=="code_reviewer" else "write",artifact,
                    correction=(parent_did,1))
                persisted=json.loads((root/state_ref).read_bytes())
            else:
                observation=harness_native(ptr,proposal,claim,action_path=artifact)
            # A reviewer correction names the immutable corrected return as its successor.
            successor={"successor":successor_ptr} if reviewer else {}
            settlement=correction.resolve(root,persisted,{"context_observation":observation,**successor})["resolution"]
            self.assertEqual(settlement["outcome"],"corrected",settlement)
            resolution=save(folder+parent_did+"-correction-resolution.json",settlement)
            self.assertEqual(publish("correction-commit",{"context_observation":observation,
                "resolution":resolution,**successor})["outcome"],"correction_committed")
            k=persisted["execution"]["project_knowledge"]
            self.assertEqual(k.get("outstanding_boundary") or k.get("expected_review"),proposal["parent_boundary"])
            self.assertEqual(k["dispatch_claim"],parent_claim)
            self.assertNotIn("correction_boundary",k)
            self.assertEqual(k["correction_lineage"][parent_did][0]["resolution"],resolution)
            self.assertEqual((root/proposal["originals"][0]["snapshot"]["ref"]).read_bytes(),
                             original_bytes)
            return successor_ptr

        def exhaust_pre_corrections(parent, parent_claim, parent_observation, artifact, malformed):
            nonlocal persisted
            import knowledge_return_correction as correction
            parent_did=parent["dispatch_id"]
            initial=copy.deepcopy(persisted["execution"]["project_knowledge"])
            active=initial["outstanding_boundary"]
            initial_token=persisted["execution"]["dispatch_return"]["cycle_token"]
            retained=[]
            def publish(operation, req):
                nonlocal persisted
                result=publish_update(root,state_ref,sha256((root/state_ref).read_bytes()),operation,req)
                persisted=json.loads((root/state_ref).read_bytes())
                return result
            def request(index):
                return {"dispatch":save(folder+parent_did+f"-exhaust-c{index}-dispatch.json",{
                    "dispatch_id":parent_did+f"-c{index}","workflow_id":workflow,
                    "agent":parent["role"],"current_state":parent["state"],"receipt_policy":"model-gate/v1",
                    "agent_config":{"model":MODEL}}),"context_observation":parent_observation}
            for index in (1,2):
                proposal=correction.prepare(root,persisted,request(index))["boundary"]
                ptr=save(folder+parent_did+f"-exhaust-c{index}-boundary.json",proposal)
                self.assertEqual(publish("correction-arm",{"boundary":ptr})["outcome"],"correction_armed")
                claim=save(folder+parent_did+f"-exhaust-c{index}-claim.json",{"contract":CLAIM,
                    "workflow_id":workflow,"boundary":ptr,"dispatch_id":proposal["dispatch_id"],
                    "intent_digest":proposal["intent_digest"]})
                publish("correction-claim",{"boundary":ptr,"claim":claim})
                # A fixture child rewrites only the canonical report. Grammar
                # remains invalid; the second child aborts after a bounded write.
                attempted=malformed+b"\n"*index
                (root/artifact).write_bytes(attempted)
                child_observation=harness_native(ptr,proposal,claim,action_path=artifact,
                    terminal_status="completed" if index==1 else "aborted")
                settle_request={"context_observation":child_observation} if child_observation else {}
                settlement=correction.resolve(root,persisted,settle_request)["resolution"]
                self.assertEqual(settlement["outcome"],"correction_failed",settlement)
                if index==2:
                    self.assertEqual(settlement["diagnostic"]["code"],"correction_native_failed")
                self.assertEqual((root/settlement["attempt_snapshots"][0]["snapshot"]["ref"]).read_bytes(),attempted)
                resolution=save(folder+parent_did+f"-exhaust-c{index}-resolution.json",settlement)
                settle_request["resolution"]=resolution
                self.assertEqual(publish("correction-commit",settle_request)["outcome"],"correction_committed")
                retained.append({"index":index,"boundary":ptr,"resolution":resolution})
                before=(root/state_ref).read_bytes()
                self.assertEqual(publish("correction-arm",{"boundary":ptr})["outcome"],"correction_already_armed")
                self.assertEqual((root/state_ref).read_bytes(),before)
                self.assertEqual(publish("correction-commit",settle_request)["outcome"],"correction_already_committed")
                self.assertEqual((root/state_ref).read_bytes(),before)
                k=persisted["execution"]["project_knowledge"]
                self.assertEqual(k["outstanding_boundary"],active)
                self.assertEqual(k["dispatch_claim"],parent_claim)
                self.assertEqual(k["correction_lineage"][parent_did],retained)
                self.assertEqual(k.get("boundary_history",[]),initial.get("boundary_history",[]))
                self.assertEqual(persisted["execution"]["dispatch_return"]["cycle_token"],initial_token)
                self.assertEqual((root/proposal["originals"][0]["snapshot"]["ref"]).read_bytes(),malformed)
            denied=request(3)
            before=(root/state_ref).read_bytes()
            with self.assertRaises(CheckError) as caught:
                correction.prepare(root,persisted,denied)
            self.assertEqual(caught.exception.code,"correction_limit_exhausted")
            probe=save(folder+parent_did+"-exhaust-c3-request.json",denied)
            run=subprocess.run([sys.executable,str(REPO_ROOT/".agents/scripts/knowledge_runtime.py"),
                "--root",str(root),"--state",state_ref,"--phase","core-correction-prepare","--core-request",probe["ref"]],
                capture_output=True,text=True,encoding="utf-8",timeout=60)
            self.assertNotEqual(run.returncode,0,run.stdout)
            self.assertIn("correction_limit_exhausted",run.stdout)
            self.assertEqual((root/state_ref).read_bytes(),before)
            # VP-034(h) cannot legally transition an unresolved parent.
            # Assert the existing guard instead of introducing a bypass.
            with self.assertRaisesRegex(CheckError,"outstanding core work"):
                advance("pre_testing_blocked","BLOCKED")
            self.assertEqual((root/state_ref).read_bytes(),before)
            request_value={"reason":"fixture correction budget exhausted"}
            proposal=correction.uncorrectable(root,persisted,request_value)
            resolution=save(folder+parent_did+"-exhaust-uncorrectable.json",proposal["resolution"])
            self.assertEqual(proposal["resolution"]["correction_lineage"],retained)
            self.assertFalse(publish("uncorrectable",{**request_value,"resolution":resolution})["ordinary_success"])
            k=persisted["execution"]["project_knowledge"]
            self.assertIsNone(k["outstanding_boundary"])
            self.assertEqual(k["correction_lineage"][parent_did],retained)
            self.assertEqual(k.get("results",[]),initial.get("results",[]))
            candidate=copy.deepcopy(persisted)
            candidate["execution"]["blocker"]={"resume_target":"PRE_IMPLEMENT_TESTING","reason":request_value["reason"]}
            ordinary_update(candidate,"pre-exhausted-blocker")
            advance("pre_testing_blocked","BLOCKED",recovery_resolution=resolution)
            self.assertEqual(persisted["testing"]["pre_implementation"]["status"],"blocked")
            advance("resume_pre_testing","PRE_IMPLEMENT_TESTING")
            self.assertEqual(persisted["execution"]["project_knowledge"]["correction_lineage"][parent_did],retained)
            with self.assertRaisesRegex(CheckError,"active mutation boundary"):
                correction.prepare(root,persisted,denied)
            candidate=copy.deepcopy(persisted)
            candidate["execution"]["blocker"]={"resume_target":"PRE_IMPLEMENT_TESTING","reason":"fixture exhausted original parent"}
            ordinary_update(candidate,"pre-exhausted-resume-blocker")
            advance("pre_testing_blocked","BLOCKED",recovery_resolution=resolution)
            advance("cancelled","CANCELLED")
            self.assertEqual(historical(root,persisted)["resolution_count"],1)
            expected=sha256((root/state_ref).read_bytes())
            diagnostic=save(folder+"pre-exhaust-terminal-recovery.json",retained_binding(root,persisted,{})["diagnostic"])
            self.assertEqual(recover_binding(root,state_ref,expected,{"diagnostic":diagnostic})["outcome"],"binding_recovered")
            self.assertEqual(sha256((root/state_ref).read_bytes()),expected)
            self.assertEqual(historical(root,persisted)["resolution_count"],1)

        visits={}
        first_post=None
        explicit_pre=None
        explicit_final=None
        for stage, agent, variant, passed_event, failed_event in stages:
            visits[stage]=visits.get(stage,0)+1
            with self.subTest(stage=stage):
                review = agent == "code_reviewer"
                if not lifecycle:
                    persisted.update(current_state=stage, active_agent=agent)
                    persisted["history"].append({"sequence": len(persisted["history"])+1,
                                                 "from_state": previous, "to_state": stage})
                    previous = stage
                else:
                    self.assertEqual(persisted["current_state"],stage)
                if blocker_preflight and stage == "TESTING":
                    self.assertIsNone(persisted["execution"].get("blocker"))
                    original = (root / state_ref).read_bytes()
                    try:
                        advance("testing_blocked", "BLOCKED")
                    except CheckError as error:
                        return str(error), original, (root / state_ref).read_bytes()
                    self.fail("testing_blocked published without a blocker")
                attempts=(1,2) if full_matrix else ((1,2,3) if s_infrastructure and stage=="PREPARE_CODEBASE" else ((2,) if lifecycle and resume and stage=="IMPLEMENTATION" and visits[stage]==2 else ((1,) if lifecycle else (1,2))))
                if logical_staging and stage=="IMPLEMENTATION":
                    attempts=((0,-1,-2,1,2,3,5,6) if logical_staging=="same_side" else
                              (0,1,2,3,4) if logical_staging in ("post_shared","skip_frontier") else (0,1,2))
                for attempt in attempts:
                    early_unit=logical_staging and stage=="IMPLEMENTATION" and attempt==0
                    early_peer=logical_staging=="same_side" and stage=="IMPLEMENTATION" and attempt in (-1,-2)
                    later_first=logical_staging=="same_side" and stage=="IMPLEMENTATION" and attempt==3
                    later_peer=logical_staging=="same_side" and stage=="IMPLEMENTATION" and attempt in (5,6)
                    post_unit=stage=="IMPLEMENTATION" and (later_first or later_peer or
                        logical_staging in ("post_shared","skip_frontier") and attempt in (3,4))
                    if early_unit or later_first:
                        attempt=1
                    elif early_peer:
                        attempt=-attempt
                    elif later_peer:
                        attempt-=4
                    elif post_unit:
                        attempt-=2
                    success = early_unit or later_first or ((attempt == 2) if full_matrix or (logical_staging and stage=="IMPLEMENTATION") else (lifecycle or attempt == 2))
                    if harness_post_retry and stage=="TESTING":
                        attempt=visits[stage]
                    unit_prefix=("early-" if early_unit else "early-peer-" if early_peer else
                                 "later-first-" if later_first else "post-" if post_unit else "")
                    did = f"{stage.lower()}-{visits[stage]}-{unit_prefix}{attempt}"
                    prefix = folder+did+"-"
                    event = passed_event if success else failed_event
                    if ((publisher_s2 == "failure" and stage == "IMPLEMENTATION")
                            or (publisher_s2 == "review_failure" and stage == "TESTING")):
                        success, event = False, failed_event
                    if s_deferral and stage=="TESTING":
                        event = "test_artifact_failure"  # real failed POST: two test-artifact shortfalls
                    if lifecycle and event in ("blocked","spec_or_scope_change_required"):
                        success=False
                    if harness_post_retry and event=="testing_blocked":
                        success=False
                    dispatch = build_dispatch(workflow_id=workflow, dispatch_id=did, current_state=stage,
                        agent=agent, variant=variant,
                        allowed_events=[passed_event, failed_event]+(["test_artifact_failure"] if s_deferral and stage=="TESTING" else []),
                        mutation_boundary={"ownership": "review_reports" if review else "test_only" if agent == "tester" else "approved_production",
                            "write_intent": "none" if review else "test_artifacts" if agent == "tester" else "production",
                            "baseline_required": not review})
                    dispatch["agent_config"]["repository_root"] = str(root)
                    if logical_staging and stage=="IMPLEMENTATION":
                        dispatch["execution_unit_id"]=("TASK-001" if early_unit else "TASK-003" if early_peer else
                            "TASK-004" if later_first else "TASK-005" if later_peer else "TASK-003" if post_unit else "TASK-002")
                    if unit_revision and not capture_pre_revision and stage=="IMPLEMENTATION":
                        dispatch["execution_unit_id"]="UNIT-002" if planning_trace else "TASK-002"
                    if (trace_units or remediation_units) and stage=="IMPLEMENTATION":
                        dispatch["execution_unit_id"]="TASK-001"
                    if harness_lifecycle:
                        dispatch["receipt_policy"]="model-gate/v1"
                        dispatch["agent_config"]["model"]=MODEL
                        dispatch["allowed_events"]=list(dict.fromkeys(dispatch["allowed_events"]))
                    dispatch_ref = save(prefix+"dispatch.json", dispatch)
                    request = {"dispatch": dispatch_ref}
                    if not review:
                        request["allowed_paths"] = [verification if agent == "tester" else (
                            remediation_source if expand_scope and stage=="REMEDIATION" else source)]
                        if logical_staging and stage=="IMPLEMENTATION" and not (early_unit or early_peer):
                            request["allowed_paths"]=[later_source if later_first or later_peer else
                                 source if logical_staging=="skip_frontier" and post_unit else expanded_source]+([source] if logical_staging=="shared" else [])
                        if capture=="greenfield" and stage=="IMPLEMENTATION" and not (early_unit or early_peer or post_unit):
                            request["allowed_paths"]+=knowledge_paths
                            # Real prepare uses actual pending registry/doc debt.
                            # Keep the same dispatch identity and omit one path.
                            if visits[stage]==1:
                                before=(root/state_ref).read_bytes()
                                denied={**request,"allowed_paths":request["allowed_paths"][:-1]}
                                with self.assertRaises(CheckError) as failure:
                                    prepare(root,persisted,denied)
                                self.assertEqual(failure.exception.code,"execution_unit_projection_invalid" if logical_staging else "pending_writer_scope_incomplete")
                                if not logical_staging:
                                    self.assertIn(knowledge_paths[-1],str(failure.exception))
                                self.assertEqual((root/state_ref).read_bytes(),before)
                    if harness_post_retry=="exhausted" and agent=="tester" and visits[stage]==1:
                        # VP-005: refuse before opening a new transport. PRE is
                        # pending but this dispatch has no reserved earlier ID;
                        # TESTING's deliberately out-of-scope path is refused.
                        denied_dispatch=copy.deepcopy(dispatch)
                        denied_dispatch["dispatch_id"]=did+"-before-open"
                        denied={"dispatch":save(prefix+"before-open-dispatch.json",denied_dispatch),
                                "allowed_paths":[verification if stage=="PRE_IMPLEMENT_TESTING" else source]}
                        expected_code=("pending_schedule_missing" if stage=="PRE_IMPLEMENT_TESTING"
                                       else "scope_exceeds_approval")
                        candidate=copy.deepcopy(persisted)
                        candidate["execution"]["blocker"]={"resume_target":stage,"reason":"fixture pre-open admission refusal"}
                        ordinary_update(candidate,prefix.rsplit("/",1)[-1]+"before-open-blocker")
                        before=copy.deepcopy(persisted)
                        names=set(p.name for p in (root/folder).iterdir())
                        refusal=admission_refusal(root,persisted,denied)
                        self.assertEqual(refusal["code"],expected_code)
                        observation_pointer=save(prefix+"before-open-observation.json",
                            {"contract":"knowledge-core-admission-observation/v1","observation":refusal["observation"]})
                        refusal["observation_pointer"]=observation_pointer
                        refusal_ref=save(prefix+"before-open-refusal.json",refusal)
                        advance("pre_testing_blocked" if stage=="PRE_IMPLEMENT_TESTING" else "testing_blocked",
                                "BLOCKED",admission_refusal=refusal_ref)
                        added=set(p.name for p in (root/folder).iterdir())-names
                        self.assertEqual(len(added),4,added)
                        self.assertEqual(persisted["execution"]["project_knowledge"].get("boundary_history"),
                                         before["execution"]["project_knowledge"].get("boundary_history"))
                        for field in ("dispatch_return","stage_clock"):
                            self.assertEqual(field in persisted["execution"],field in before["execution"])
                            self.assertEqual(persisted["execution"].get(field),before["execution"].get(field))
                        self.assertEqual(persisted["testing"]["cycle"],before["testing"]["cycle"])
                        if stage=="PRE_IMPLEMENT_TESTING":
                            self.assertEqual(persisted["testing"]["pre_implementation"]["status"],"blocked")
                        advance("resume_pre_testing" if stage=="PRE_IMPLEMENT_TESTING" else "resume_testing",stage)
                    token=did
                    if agent == "tester":
                        if lifecycle:
                            save(state_ref,persisted)
                            extra=["--testing-source-state",persisted["testing"]["source_state"],"--report",persisted["artifacts"]["implementation_report"]] if stage=="TESTING" else []
                            if s_deferral and stage=="TESTING":
                                extra+=["--case-id","VP-002"]
                            if planning_trace:
                                slot="pre_test_execution_plan" if stage=="PRE_IMPLEMENT_TESTING" else "test_execution_plan"
                                path=root/persisted["artifacts"][slot]
                                original_plan=path.read_bytes()
                                bad_plan=json.loads(original_plan)
                                if stage=="PRE_IMPLEMENT_TESTING":
                                    bad_plan["obligations"][0]["expected_result"]="unapproved expectation"
                                    reason="omits or changes approved obligations"
                                else:
                                    bad_plan["selected_cases"]["direct"]=[]
                                    reason="omits mandatory verification"
                                before_open=(root/state_ref).read_bytes()
                                try:
                                    path.write_bytes(canonical_bytes(bad_plan))
                                    if stage=="TESTING":
                                        # Existing dispatch-envelope membership guard runs
                                        # before the core trace guard. Exercise that refusal
                                        # separately, then leave the VP ID in the excluded
                                        # list to reach the actual mandatory-selection guard.
                                        denied=stage_tool("open","--case-id","VP-001","--requirement-id","REQ-001",*extra,expected=1)
                                        self.assertFalse(denied["dispatch_authorized"],denied)
                                        self.assertIsNone(denied["cycle_token"])
                                        self.assertTrue(any("case ID VP-001: not present in test_execution_plan" in e
                                                            for e in denied["errors"]),denied)
                                        self.assertEqual((root/state_ref).read_bytes(),before_open)
                                        bad_plan["excluded_cases"]=[{"case_id":"VP-001","reason":"fixture impact exclusion"}]
                                        path.write_bytes(canonical_bytes(bad_plan))
                                    from knowledge_stage_evidence import tester_inputs
                                    with self.assertRaisesRegex(CheckError,reason):
                                        tester_inputs(root,persisted)
                                    denied=stage_tool("open","--case-id","VP-001","--requirement-id","REQ-001",*extra,expected=1)
                                    self.assertFalse(denied["dispatch_authorized"],denied)
                                    self.assertIsNone(denied["cycle_token"])
                                    self.assertTrue(any(reason in e for e in denied["errors"]),denied)
                                    info=denied["validation_diagnostic"]
                                    self.assertEqual(info["code"],"planning_trace_invalid")
                                    self.assertEqual(info["operation"],"tester-open")
                                    self.assertFalse(info["retry_safe"])
                                    self.assertFalse(info["transition_authorized"])
                                    self.assertEqual((root/state_ref).read_bytes(),before_open)
                                finally:
                                    path.write_bytes(original_plan)
                            if open_capture is not None:
                                open_capture("pre_open", stage, root)
                            if s_prelude is not None and stage=="PRE_IMPLEMENT_TESTING":
                                s_prelude(root)  # real publications before the first dispatch; state is re-read below
                            opened=stage_tool("open","--case-id","VP-001","--requirement-id","REQ-001",*extra)
                            token=opened["cycle_token"]
                            persisted=json.loads((root/state_ref).read_text(encoding="utf-8"))
                            # A stage-open plan cannot be silently rewritten before arm.
                            plan_slot="pre_test_execution_plan" if stage=="PRE_IMPLEMENT_TESTING" else "test_execution_plan"
                            plan_path=root/persisted["artifacts"][plan_slot]
                            original_bytes=plan_path.read_bytes()
                            plan_path.write_bytes(original_bytes+b" ")
                            try:
                                with self.assertRaisesRegex(CheckError,"execution plan differs"):
                                    prepare(root,persisted,request)
                            finally:
                                plan_path.write_bytes(original_bytes)
                        else:
                            persisted["execution"]["dispatch_return"] = {"cycle_token": did}
                    before = save(state_ref, persisted)
                    if stage == "PREPARE_CODEBASE" and attempt == 1:
                        bad_dispatch = save(prefix+"wrong-variant.json", {**dispatch, "variant": "implementer.change"})
                        with self.assertRaises(CheckError):
                            prepare(root, persisted, {**request, "dispatch": bad_dispatch})
                    if lifecycle and review:
                        exhausted=copy.deepcopy(persisted)
                        exhausted["execution"]["review_cycle"]=exhausted["execution"]["max_review_cycles"]
                        with self.assertRaisesRegex(CheckError,"Review cycle limit exhausted"):
                            prepare(root,exhausted,request,review=True)
                    if logical_staging and early_unit:
                        writer_dispatch={**dispatch,"dispatch_id":did+"-premature-writer","execution_unit_id":"TASK-002"}
                        with self.assertRaises(CheckError):
                            prepare(root,persisted,{"dispatch":save(prefix+"premature-writer.json",writer_dispatch),
                                                   "allowed_paths":[expanded_source]+knowledge_paths+([source] if logical_staging=="shared" else [])})
                        if logical_staging=="post_shared":
                            before_post=(root/state_ref).read_bytes()
                            later_dispatch={**dispatch,"dispatch_id":did+"-premature-post","execution_unit_id":"TASK-003"}
                            with self.assertRaises(CheckError):
                                prepare(root,persisted,{"dispatch":save(prefix+"premature-post.json",later_dispatch),
                                                       "allowed_paths":[expanded_source]})
                            self.assertEqual((root/state_ref).read_bytes(),before_post)
                    if logical_staging=="skip_frontier" and stage=="IMPLEMENTATION":
                        before_skip=(root/state_ref).read_bytes()
                        if not early_unit and not post_unit:
                            # The successor depends directly on TASK-001, not the
                            # writer. Debt still blocks it before either writer attempt.
                            later_dispatch={**dispatch,"dispatch_id":did+"-premature-post","execution_unit_id":"TASK-003"}
                            with self.assertRaisesRegex(CheckError,"lacks approved logical deferral or writer authority") as failure:
                                prepare(root,persisted,{"dispatch":save(prefix+"premature-post.json",later_dispatch),
                                                       "allowed_paths":[source]})
                            self.assertEqual(failure.exception.code,"pending_schedule_missing")
                            self.assertEqual((root/state_ref).read_bytes(),before_skip)
                        if post_unit and attempt==1:
                            # Writer is accepted, but a stale retained owner cannot
                            # be handed off. Restore exact bytes before normal prepare.
                            path=root/source
                            original=path.read_bytes()
                            try:
                                path.write_bytes(original+b"stale")
                                with self.assertRaisesRegex(CheckError,"Accepted execution unit evidence is stale: TASK-001") as failure:
                                    prepare(root,persisted,request)
                                self.assertEqual(failure.exception.code,"execution_unit_projection_invalid")
                                self.assertEqual((root/state_ref).read_bytes(),before_skip)
                            finally:
                                path.write_bytes(original)
                    if planning_trace and not review:
                        denied={**request,"allowed_paths":request["allowed_paths"]+[source if agent=="tester" else verification]}
                        state_bytes=(root/state_ref).read_bytes()
                        if remediation_units and stage=="TESTING" and visits[stage]>1:
                            # The revised intent protects completed unit paths before trace admission.
                            with self.assertRaisesRegex(CheckError,"Post-unit remediation cannot mutate retained implementation ownership") as failure:
                                prepare(root,persisted,denied)
                            self.assertEqual(failure.exception.code,"execution_unit_projection_invalid")
                            self.assertEqual((root/state_ref).read_bytes(),state_bytes)
                            # The new remediation-only path is not a retained unit path,
                            # but still lies outside the tester's declared task ownership.
                            denied={**request,"allowed_paths":request["allowed_paths"]+[expanded_source]}
                        with self.assertRaisesRegex(CheckError,"dispatch scope exceeds declared task ownership") as failure:
                            prepare(root,persisted,denied)
                        self.assertEqual(failure.exception.code,"planning_trace_invalid")
                        self.assertEqual((root/state_ref).read_bytes(),state_bytes)
                    if s_replace and stage == "IMPLEMENTATION":
                        # RR1 VP-009: a targeted S corrective top-level dispatch (named open root, correction purpose).
                        s_fx = SLifecycle(self, root=root)
                        s_policy, s_view = s_fx.projection()
                        s_rid = s_view["open_roots"][0]
                        s_before = {"workflow": s_view["workflow_spend"], "root": s_view["root_spend"][s_rid],
                                    "slots": copy.deepcopy(s_view["slot_spend"])}
                        request["targeted_roots"] = [s_rid]
                    if publisher_s2 == "authority" and not review:
                        for scenario in ("wrong_role", "opposite_role_path"):
                            with self.subTest(publisher_s2_admission=scenario, stage=stage):
                                denied = dict(request)
                                if scenario == "wrong_role":
                                    wrong_dispatch = {**dispatch, "agent": "implementer" if agent == "tester" else "tester"}
                                    denied["dispatch"] = save(prefix+"wrong-role.json", wrong_dispatch)
                                else:
                                    denied["allowed_paths"] = [source if agent == "tester" else verification]
                                original_state = (root/state_ref).read_bytes()
                                with self.assertRaises(CheckError):
                                    prepare(root, persisted, denied)
                                self.assertEqual((root/state_ref).read_bytes(), original_state)
                    if publisher_s2 == "review" and review:
                        # After acceptance the report alias is replaceable. Admission
                        # consumes the exact current receipt and its retained report.
                        from knowledge_core import pointer, closed as pinned_closed
                        records = pinned_closed(root, workflow, persisted["execution"]["project_knowledge"])
                        final_boundary, final_resolution = records[-1]
                        final_receipt = pointer(root, workflow, final_resolution["receipt"])
                        self.assertEqual(final_boundary["state"], "TESTING")
                        retained = next(pair["snapshot"] for pair in final_resolution["artifact_snapshots"]
                                        if pair["original"] == final_receipt["tester_delivery"])
                        final_path = root/retained["ref"]
                        final_bytes = final_path.read_bytes()
                        original_state = (root/state_ref).read_bytes()
                        # These are integrity probes only, not unsuccessful/nonfinal lineage.
                        for scenario in ("missing_final", "stale_final", "corrupt_failed_report", "corrupt_pre_report"):
                            with self.subTest(publisher_s2_review_admission=scenario):
                                try:
                                    if scenario == "missing_final":
                                        final_path.unlink()
                                    elif scenario == "stale_final":
                                        final_path.write_bytes(final_bytes+b" ")
                                    elif scenario == "corrupt_failed_report":
                                        final_path.write_bytes(canonical_bytes({**json.loads(final_bytes), "status": "failed"}))
                                    else:
                                        final_path.write_bytes((root/persisted["artifacts"]["pre_test_report"]).read_bytes())
                                    with self.assertRaises(CheckError):
                                        prepare(root, persisted, request, review=True)
                                    self.assertEqual((root/state_ref).read_bytes(), original_state)
                                finally:
                                    final_path.write_bytes(final_bytes)
                    proposal = prepare(root, persisted, request, review=review)
                    self.assertEqual(proposal["boundary"]["attempt"], attempt)
                    if publisher_s2 == "review" and review:
                        self.assertEqual(proposal["boundary"]["latest_result_sha256"],
                                         final_resolution["receipt"]["sha256"])
                        return
                    if (trace_units or remediation_units) and stage=="IMPLEMENTATION":
                        self.assertEqual(proposal["boundary"]["execution_unit_id"],"TASK-001")
                    if logical_staging and stage=="IMPLEMENTATION":
                        if early_unit:
                            early_slot=proposal["boundary"]["slot_id"]
                        elif early_peer:
                            if attempt==1:
                                early_peer_slot=proposal["boundary"]["slot_id"]
                                self.assertNotEqual(early_peer_slot,early_slot)
                            else:
                                self.assertEqual(proposal["boundary"]["slot_id"],early_peer_slot)
                            self.assertTrue(proposal["preflight"]["pending"])
                            self.assertEqual(proposal["boundary"]["staging_slot"],"unit:TASK-003")
                        elif later_first:
                            later_first_slot=proposal["boundary"]["slot_id"]
                            self.assertNotIn(later_first_slot,(early_slot,early_peer_slot,writer_slot))
                            self.assertIsNone(proposal["boundary"]["staging_slot"])
                            self.assertEqual(proposal["preflight"]["pending"],[])
                        elif post_unit:
                            if attempt==1:
                                post_slot=proposal["boundary"]["slot_id"]
                                self.assertNotIn(post_slot,(early_slot,writer_slot))
                                if later_peer:
                                    self.assertNotIn(post_slot,(later_first_slot,early_peer_slot))
                            else:
                                self.assertEqual(proposal["boundary"]["slot_id"],post_slot)
                            self.assertIsNone(proposal["boundary"]["staging_slot"])
                            self.assertEqual(proposal["preflight"]["pending"],[])
                        elif attempt==1:
                            writer_slot=proposal["boundary"]["slot_id"]
                            self.assertNotEqual(writer_slot,early_slot)
                        else:
                            self.assertEqual(proposal["boundary"]["slot_id"],writer_slot)
                    if harness_post_retry and stage=="TESTING":
                        if attempt==1:
                            first_post=(proposal["boundary"]["slot_id"],persisted["testing"]["cycle"])
                        else:
                            self.assertEqual((proposal["boundary"]["slot_id"],persisted["testing"]["cycle"]),first_post)
                            self.assertIsNone(proposal["boundary"]["staging_slot"])
                            # A clean interpreter must independently reproduce
                            # the exact retry proposal before arm.
                            probe=save(prefix+"prepare-request.json",request)
                            proc=subprocess.run([sys.executable,str(REPO_ROOT/".agents/scripts/knowledge_runtime.py"),
                                "--root",str(root),"--state",state_ref,"--phase","core-prepare",
                                "--core-request",probe["ref"]],capture_output=True,text=True,timeout=60)
                            self.assertEqual(proc.returncode,0,proc.stdout+proc.stderr)
                            self.assertEqual(json.loads(proc.stdout)["boundary"],proposal["boundary"])
                    for key in ("readiness",) if review else ("baseline", "preflight"):
                        request[key] = save(prefix+key+".json", proposal[key])
                    boundary = dict(proposal["boundary"])
                    boundary.update({key: request[key] for key in ("readiness",) if review})
                    if not review:
                        boundary.update(baseline=request["baseline"], preflight=request["preflight"])
                    active = save(prefix+"boundary.json", boundary)
                    request["boundary"] = active
                    armed = publish_update(root, state_ref, before["sha256"], "review-arm" if review else "arm", request)
                    if open_capture is not None:
                        extra = {"role": agent, "dispatch": did, "boundary": active,
                                 "scope": request.get("allowed_paths", [])}
                        if s_guard:
                            extra["transcript"] = _b64(native_transcript(
                                "read" if review else "write",
                                verification if agent == "tester" else source)).decode()
                        open_capture("armed", stage, root, extra)
                    if s_replace and stage == "IMPLEMENTATION":
                        # Original targeted dispatch is reserved: one workflow total, one root round, slot C, D and E.
                        orig_slot = boundary["slot_id"]
                        self.assertEqual(boundary["retry_reservation"]["category"], "correction")
                        self.assertEqual(boundary["targeted_roots"], [s_rid])
                        self.assertNotIn(orig_slot, s_before["slots"])
                        _, s_armed = s_fx.projection()
                        self.assertEqual((s_armed["workflow_spend"], s_armed["root_spend"][s_rid]),
                                         (s_before["workflow"] + 1, s_before["root"] + 1))
                        self.assertEqual(s_armed["slot_spend"][orig_slot], {
                            "dispatches": 1, "executions": 0, "reserved": 1, "corrections": 1,
                            "task_retries": 0, "infrastructure": 0, "no_start": 0})
                        # Claim, then prove the owner's exact pre-start veto with an unchanged workspace.
                        claim = save(prefix+"claim.json", {"contract": CLAIM, "workflow_id": workflow,
                            "boundary": active, "dispatch_id": did, "intent_digest": req["intent"]["sha256"]})
                        publish_update(root, state_ref, armed["state_sha256"], "claim", {"boundary": active, "claim": claim})
                        persisted = json.loads((root/state_ref).read_text(encoding="utf-8"))
                        workspace_before = (root/source).read_bytes() if (root/source).exists() else None
                        save(lifecycle_ref(workflow, active, "vetoed"), {"contract": "knowledge-core-native-veto/v1",
                            "workflow_id": workflow, "boundary": active, "claim": claim, "dispatch_id": did, "role": agent,
                            "state": stage, "owner": owner, "tool_call_id": "call", "index": 0,
                            "reason": "fixture owner veto before native start"})
                        veto_diag = save(prefix+"veto-diagnostic.json", no_start(root, persisted, {})["diagnostic"])
                        veto_res = save(prefix+"veto-resolution.json", no_start(root, persisted, {"diagnostic": veto_diag})["resolution"])
                        before = save(state_ref, persisted)
                        publish_update(root, state_ref, before["sha256"], "no-start", {"diagnostic": veto_diag, "resolution": veto_res})
                        self.assertEqual((root/source).read_bytes() if (root/source).exists() else None, workspace_before)
                        persisted = json.loads((root/state_ref).read_text(encoding="utf-8"))
                        _, s_vetoed = s_fx.projection()
                        # E is released without any execution; D, total, slot C and the root round remain spent.
                        self.assertEqual(s_vetoed["slot_spend"][orig_slot], {
                            "dispatches": 1, "executions": 0, "reserved": 0, "corrections": 1,
                            "task_retries": 0, "infrastructure": 0, "no_start": 0})
                        self.assertEqual((s_vetoed["workflow_spend"], s_vetoed["root_spend"][s_rid]),
                                         (s_before["workflow"] + 1, s_before["root"] + 1))
                        # The replacement of the unexecuted original: same slot, purpose N, roots carried.
                        s_replacement = {**copy.deepcopy(dispatch), "dispatch_id": did+"-replacement"}
                        s_request = {"dispatch": save(prefix+"replacement-dispatch.json", s_replacement),
                                     "allowed_paths": request["allowed_paths"], "targeted_roots": [s_rid]}
                        s_proposal = prepare(root, persisted, s_request)
                        s_boundary = dict(s_proposal["boundary"])
                        self.assertEqual(s_boundary["slot_id"], orig_slot)
                        self.assertEqual(s_boundary["retry_reservation"]["category"], "no_start")
                        self.assertEqual(s_boundary["retry_reservation"]["roots"], [s_rid])
                        for key in ("baseline", "preflight"):
                            s_request[key] = save(prefix+"replacement-"+key+".json", s_proposal[key])
                        s_boundary.update(baseline=s_request["baseline"], preflight=s_request["preflight"])
                        s_request["boundary"] = save(prefix+"replacement-boundary.json", s_boundary)
                        publish_update(root, state_ref, sha256((root/state_ref).read_bytes()), "arm", s_request)
                        _, s_replaced = s_fx.projection()
                        # One more workflow total and one N; no new C and no new root round; no execution so far.
                        self.assertEqual(s_replaced["workflow_spend"], s_before["workflow"] + 2)
                        self.assertEqual(s_replaced["root_spend"][s_rid], s_before["root"] + 1)
                        self.assertEqual(s_replaced["roots"][s_rid]["rounds"], s_before["root"] + 1)
                        self.assertEqual(s_replaced["slot_spend"][orig_slot], {
                            "dispatches": 2, "executions": 0, "reserved": 1, "corrections": 1,
                            "task_retries": 0, "infrastructure": 0, "no_start": 1})
                        self.assertEqual(s_fx.fresh_verify(), {"ok": True})
                        return "s_replaced"
                    if index_refusal:
                        original = (root / state_ref).read_bytes()
                        try:
                            publish_update(root, state_ref, sha256(original), "index-result", {})
                        except CheckError as error:
                            return str(error), original, (root / state_ref).read_bytes()
                        self.fail("protected indexing accepted an unprofiled boundary")
                    if schedule_retry and stage==("PRE_IMPLEMENT_TESTING" if schedule_retry is True else "IMPLEMENTATION"):
                        # PRE-O-015 (REQ-012, VP-013): ordered reserved early retry; unprofiled (B3 off) staged workflow.
                        persisted=json.loads((root/state_ref).read_text(encoding="utf-8"))
                        claim=save(prefix+"claim.json",{"contract": CLAIM,"workflow_id":workflow,"boundary":active,
                                   "dispatch_id":did,"intent_digest":req["intent"]["sha256"]})
                        publish_update(root,state_ref,armed["state_sha256"],"claim",{"boundary":active,"claim":claim})
                        persisted=json.loads((root/state_ref).read_text(encoding="utf-8"))
                        save(lifecycle_ref(workflow,active,"vetoed"),{"contract":"knowledge-core-native-veto/v1",
                            "workflow_id":workflow,"boundary":active,"claim":claim,"dispatch_id":did,"role":agent,
                            "state":stage,"owner":owner,"tool_call_id":"call","index":0,"reason":"fixture E unsuccessful"})
                        d=save(prefix+"veto-diagnostic.json",no_start(root,persisted,{})["diagnostic"])
                        r=save(prefix+"veto-resolution.json",no_start(root,persisted,{"diagnostic":d})["resolution"])
                        before=save(state_ref,persisted)
                        publish_update(root,state_ref,before["sha256"],"no-start",{"diagnostic":d,"resolution":r})
                        persisted=json.loads((root/state_ref).read_text(encoding="utf-8"))
                        def attempt_of(dispatch_id):
                            copy_dispatch=copy.deepcopy(dispatch);copy_dispatch["dispatch_id"]=dispatch_id
                            return prepare(root,persisted,{"dispatch":save(folder+dispatch_id+"-dispatch.json",copy_dispatch),
                                                           "allowed_paths":request["allowed_paths"]})["boundary"]
                        if schedule_retry=="writer":
                            # VP-013: W resolved unsuccessfully; a W retry and an earlier dispatch after W are refused.
                            with self.assertRaisesRegex(CheckError,"Scheduled retry requires reserved earlier ID or explicit reapproval"):
                                attempt_of("implementation-1-2")
                            with self.assertRaisesRegex(CheckError,"Earlier dispatch after writer deadline"):
                                attempt_of("pre_implement_testing-1-2")
                            return
                        reserved=attempt_of("pre_implement_testing-1-2")
                        self.assertEqual(reserved["attempt"],2)
                        self.assertNotIn("retry_reservation",reserved)
                        with self.assertRaisesRegex(CheckError,"Scheduled retry requires reserved earlier ID or explicit reapproval|has no reservation; reserve PRE retries"):
                            attempt_of("pre_implement_testing-unreserved-retry")
                        return
                    if recovery_cancel and stage=="IMPLEMENTATION":
                        persisted=json.loads((root/state_ref).read_text(encoding="utf-8"))
                        if stop_fence:
                            from knowledge_recovery import stop_fence_ref
                            from check_knowledge_targets import canonical_digest as stop_history_digest
                            snapshot=(root/state_ref).read_bytes()
                            kstop=persisted["execution"]["project_knowledge"]
                            confirmation=save(prefix+"user-stop-confirmation.json",{
                                "contract":"knowledge-core-outstanding-stop-confirmation/v1",
                                "workflow_id":workflow,"decision":"cancel",
                                "from_state":"IMPLEMENTATION","state_sha256":sha256(snapshot),
                                "history_digest":stop_history_digest(persisted["history"]),
                                "intent":kstop["intent"],"boundary":active,"claim":None,
                                "native_owner":owner,"owner_epoch":boundary.get("owner_epoch"),
                                "user_message":"User explicitly requests cancellation and retained mutation review"})
                            stop_request={"boundary":active,"confirmation":confirmation}
                            stopped=publish_update(root,state_ref,sha256(snapshot),"request-stop",stop_request)
                            self.assertEqual(stopped["outcome"],"stop_fenced")
                            self.assertFalse(stopped["release_authorized"])
                            self.assertEqual((root/state_ref).read_bytes(),snapshot)
                            self.assertEqual(stopped["stop_fence"]["ref"],stop_fence_ref(workflow))
                            self.assertEqual(recovery_status(root,persisted)["stop_fence"],stopped["stop_fence"])
                            repeated=publish_update(root,state_ref,sha256(snapshot),"request-stop",stop_request)
                            self.assertEqual(repeated["outcome"],"already_fenced")
                            changed=save(prefix+"changed-stop-confirmation.json",{
                                **json.loads((root/confirmation["ref"]).read_text(encoding="utf-8")),
                                "user_message":"Conflicting stop declaration"})
                            with self.assertRaisesRegex(CheckError,"Conflicting immutable stop fence"):
                                publish_update(root,state_ref,sha256(snapshot),"request-stop",
                                               {"boundary":active,"confirmation":changed})
                        diag=save(prefix+"no-start.json",{"contract":"knowledge-core-no-start/v1","workflow_id":workflow,
                            "boundary":active,"dispatch_id":did,"outcome":"not_started","source":"cooperating-dispatch-owner","reason":"fixture never dispatched"})
                        recovery=no_start(root,persisted,{"diagnostic":diag})["resolution"]
                        if protected_delivery:
                            self.assertEqual(recovery["contract"],"knowledge-core-resolution/v2")
                            self.assertEqual(recovery["return_disposition"],"not_delivered")
                        resolution=save(prefix+"recovery-resolution.json",recovery)
                        before=save(state_ref,persisted)
                        publish_update(root,state_ref,before["sha256"],"no-start",{"diagnostic":diag,"resolution":resolution})
                        persisted=json.loads((root/state_ref).read_text(encoding="utf-8"))
                        ordinary=copy.deepcopy(persisted)
                        ordinary["execution"]["blocker"]={"resume_target":"IMPLEMENTATION","reason":"verified no-start fixture"}
                        ordinary_update(ordinary,"recovery-blocker")
                        with self.assertRaises(CheckError):
                            advance("blocked","BLOCKED")
                        if stop_fence:
                            replay=copy.deepcopy(dispatch)
                            replay["dispatch_id"]=did+"-forbidden-retry"
                            retry_ref=save(prefix+"forbidden-retry-dispatch.json",replay)
                            with self.assertRaisesRegex(CheckError,"stop fence"):
                                prepare(root,persisted,{"dispatch":retry_ref,
                                                        "allowed_paths":request["allowed_paths"]})
                        advance("blocked","BLOCKED",recovery_resolution=resolution)
                        advance("cancelled","CANCELLED")
                        self.assertEqual(persisted["status"],"cancelled")
                        self.assertEqual(historical(root,persisted)["resolution_count"],2)
                        return
                    if s_guard:
                        claim = None  # the real guard publishes the claim with the native admission below
                    else:
                        claim = save(prefix+"claim.json", {"contract": CLAIM, "workflow_id": workflow,
                            "boundary": active, "dispatch_id": did, "intent_digest": req["intent"]["sha256"]})
                        if publisher_s2 == "authority":
                            self.publisher_s2_claim_checks(root, state_ref, request, claim, source, verification)
                        publish_update(root, state_ref, armed["state_sha256"], "claim", {"boundary": active, "claim": claim})
                        if publisher_s2 == "authority":
                            winner = (root/state_ref).read_bytes()
                            # Deterministic interleaving: both attempts pin the armed preimage;
                            # the second arrives after the winner, then retries at current revision.
                            for scenario, digest in (("competing_preimage", armed["state_sha256"]),
                                                     ("duplicate_current", sha256(winner))):
                                with self.subTest(publisher_s2_claim=scenario, stage=stage):
                                    with self.assertRaises(CheckError) as refused:
                                        publish_update(root, state_ref, digest, "claim", {"boundary": active, "claim": claim})
                                    if scenario == "competing_preimage":
                                        self.assertEqual(refused.exception.code, "state_precondition_mismatch")
                                        self.assertEqual(refused.exception.expected_state_sha256, armed["state_sha256"])
                                        self.assertEqual(refused.exception.observed_state_sha256, sha256(winner))
                                    else:
                                        self.assertEqual(refused.exception.code, "core_boundary_invalid")
                                        self.assertEqual(str(refused.exception), "Exactly one unclaimed armed boundary required")
                                    self.assertEqual((root/state_ref).read_bytes(), winner)
                            self.assertEqual(json.loads(winner)["execution"]["project_knowledge"]["dispatch_claim"], claim)
                            if stage == "IMPLEMENTATION":
                                return
                    if stop_claimed and stage=="IMPLEMENTATION":
                        from knowledge_recovery import stop_fence_ref
                        from check_knowledge_targets import canonical_digest as stop_history_digest
                        persisted=json.loads((root/state_ref).read_text(encoding="utf-8"))
                        original=(root/state_ref).read_bytes()
                        kstop=persisted["execution"]["project_knowledge"]
                        fields={
                            "contract":"knowledge-core-outstanding-stop-confirmation/v1",
                            "workflow_id":workflow,"decision":"cancel",
                            "from_state":stage,"state_sha256":sha256(original),
                            "history_digest":stop_history_digest(persisted["history"]),
                            "intent":kstop["intent"],"boundary":active,
                            "claim":claim,"native_owner":owner,
                            "owner_epoch":boundary.get("owner_epoch"),
                            "user_message":"Explicit user cancellation; retain claimed active execution"
                        }
                        for label,overrides in (("stale-state",{"state_sha256":"0"*64}),
                                                ("stale-epoch",{"owner_epoch":-1})):
                            invalid=save(prefix+label+"-stop.json",{**fields,**overrides})
                            with self.assertRaises(CheckError):
                                publish_update(root,state_ref,sha256(original),"request-stop",
                                               {"boundary":active,"confirmation":invalid})
                            self.assertEqual((root/state_ref).read_bytes(),original)
                        wrong=save(prefix+"wrong-owner-stop.json",{**fields,"native_owner":"f"*64})
                        with self.assertRaises(CheckError):
                            publish_update(root,state_ref,sha256(original),"request-stop",
                                           {"boundary":active,"confirmation":wrong})
                        self.assertEqual((root/state_ref).read_bytes(),original)
                        confirmation=save(prefix+"claimed-stop-confirmation.json",fields)
                        def recover_crashed_stop_lock(label):
                            script=("import os,sys,json; from pathlib import Path; "
                                    "sys.path.insert(0,sys.argv[1]); "
                                    "from runtime_state_publication import state_lock; "
                                    "lock=state_lock(Path(sys.argv[2])/sys.argv[3],sys.argv[4],"
                                    "operation='request-stop',boundary=json.loads(sys.argv[5])); "
                                    "lock.__enter__(); os._exit(0)")
                            child=subprocess.run([sys.executable,"-c",script,str(REPO_ROOT/".agents/scripts"),
                                str(root),state_ref,sha256(original),json.dumps(active)],
                                capture_output=True,text=True)
                            self.assertEqual(child.returncode,0,child.stdout+child.stderr)
                            evidence=save(prefix+label+"-stop-lock.json",retained_lock(root,persisted,{})["diagnostic"])
                            recovered=publish_update(root,state_ref,sha256(original),"recover-lock",{"diagnostic":evidence})
                            self.assertEqual(recovered["outcome"],"publication_lock_recovered")
                            self.assertEqual((root/state_ref).read_bytes(),original)
                        recover_crashed_stop_lock("before")
                        self.assertFalse((root/stop_fence_ref(workflow)).exists())
                        stop_request=save(prefix+"claimed-stop-request.json",
                                          {"boundary":active,"confirmation":confirmation})
                        proc=subprocess.run([sys.executable,str(REPO_ROOT/".agents/scripts/knowledge_runtime.py"),
                            "--root",str(root),"--state",state_ref,"--phase","activation-publish",
                            "--publish-operation","request-stop",
                            "--expected-state-sha256",sha256(original),
                            "--core-request",stop_request["ref"]],
                            capture_output=True,text=True,encoding="utf-8")
                        self.assertEqual(proc.returncode,0,proc.stdout+proc.stderr)
                        stopped=json.loads(proc.stdout)
                        self.assertEqual(stopped["outcome"],"stop_fenced")
                        self.assertEqual(stopped["stop_fence"]["ref"],stop_fence_ref(workflow))
                        self.assertFalse(stopped["release_authorized"])
                        self.assertFalse(stopped["successor_authorized"])
                        self.assertEqual((root/state_ref).read_bytes(),original)
                        same=publish_update(root,state_ref,sha256(original),"request-stop",
                                            {"boundary":active,"confirmation":confirmation})
                        self.assertEqual(same["outcome"],"already_fenced")
                        fence_bytes=(root/stopped["stop_fence"]["ref"]).read_bytes()
                        recover_crashed_stop_lock("after")
                        self.assertEqual((root/stopped["stop_fence"]["ref"]).read_bytes(),fence_bytes)
                        self.assertEqual(recovery_status(root,persisted)["status"],"unknown")
                        admission=save(lifecycle_ref(workflow,active,"admitted"),{
                            "contract":"knowledge-core-native-admission/v1","workflow_id":workflow,
                            "boundary":active,"claim":claim,"dispatch_id":did,
                            "role":agent,"state":stage,"owner":owner,
                            "tool_call_id":did,"index":0})
                        start=save(lifecycle_ref(workflow,active,"started"),{
                            "contract":"knowledge-core-native-start/v1","admission":admission,
                            "child_id":did,"session_sha256":"b"*64})
                        native=recovery_status(root,persisted)
                        self.assertEqual(native["status"],"started")
                        self.assertEqual(native["stop_recovery_assessment"]["route"],
                                         "retain_fence_until_verified_cessation")
                        self.assertEqual(native["stop_fence"],stopped["stop_fence"])
                        replay=publish_update(root,state_ref,sha256(original),"request-stop",
                                              {"boundary":active,"confirmation":confirmation})
                        self.assertEqual(replay["outcome"],"already_fenced")
                        self.assertEqual(replay["stop_fence"],stopped["stop_fence"])
                        self.assertEqual((root/stopped["stop_fence"]["ref"]).read_bytes(),fence_bytes)
                        self.assertFalse(native["stop_recovery_assessment"]["release_authorized"])
                        self.assertFalse(native["stop_recovery_assessment"]["successor_authorized"])
                        if stop_native_terminal:
                            # A signed cooperating terminal and exact unchanged
                            # Git baseline make an interrupted resolution possible.
                            # Stop authority still cannot bypass W03 reconciliation
                            # or turn partial work into accepted delivery.
                            terminal=save(lifecycle_ref(workflow,active,"terminal"),{
                                "contract":"knowledge-core-native-terminal/v1",
                                "admission":admission,"started":start,"child_id":did,
                                "session_sha256":"b"*64,"status":"aborted"})
                            observed=recovery_status(root,persisted)
                            self.assertEqual(observed["status"],"aborted")
                            self.assertEqual(observed["stop_fence"],stopped["stop_fence"])
                            replay=publish_update(root,state_ref,sha256(original),"request-stop",
                                                  {"boundary":active,"confirmation":confirmation})
                            self.assertEqual(replay["outcome"],"already_fenced")
                            self.assertEqual((root/stopped["stop_fence"]["ref"]).read_bytes(),fence_bytes)
                            with self.assertRaises(CheckError):
                                advance("implementation_ready","TESTING")
                            # The original cancel intent remains fenced even
                            # after native terminal; no inferred release.
                            self.assertEqual(kstop["outstanding_boundary"],active)
                            self.assertEqual(kstop["dispatch_claim"],claim)
                            self.assertEqual((root/state_ref).read_bytes(),original)
                            # Exercise the actual interrupted publisher before terminal
                            # cancellation. No ordinary delivery may be manufactured.
                            with self.assertRaises(CheckError):
                                retained_binding(root,persisted,{})
                            outputs=copy.deepcopy(persisted["metadata"]["raw_context"]["agent_outputs"])
                            if stop_partial:
                                from knowledge_core import pointer as debt_pointer
                                intent_value=debt_pointer(root,workflow,kstop["intent"])
                                source_path=root/source
                                ws.write(source,"retained partial stop mutation")
                                changed_bytes=source_path.read_bytes()
                                with self.assertRaisesRegex(CheckError,"unresolved workspace delta"):
                                    interrupted(root,persisted,{})
                                partial=save(prefix+"stop-partial.json",partial_mutation(root,persisted,{})["diagnostic"])
                                recorded=publish_update(root,state_ref,sha256(original),"record-partial",{"diagnostic":partial})
                                self.assertEqual(recorded["outcome"],"partial_mutation_recorded")
                                persisted=json.loads((root/state_ref).read_bytes())
                                held_bytes=(root/state_ref).read_bytes()
                                observed=recovery_status(root,persisted)
                                self.assertEqual(observed["partial_recovery"],partial)
                                self.assertEqual(observed["stop_fence"],stopped["stop_fence"])
                                self.assertEqual(observed["stop_recovery_assessment"]["route"],"reconcile_recorded_partial_mutation")
                                self.assertFalse(observed["stop_recovery_assessment"]["release_authorized"])
                                self.assertFalse(observed["stop_recovery_assessment"]["successor_authorized"])
                                self.assertEqual(persisted["metadata"]["raw_context"]["agent_outputs"],outputs)
                                self.assertEqual(persisted["execution"]["project_knowledge"]["intent"],kstop["intent"])
                                self.assertTrue(intent_value["enabled"])
                                self.assertTrue(knowledge_paths)
                                for path in knowledge_paths:
                                    self.assertNotIn(path,json.loads((root/partial["ref"]).read_bytes())["changed_paths"])
                                with self.assertRaises(CheckError):
                                    interrupted(root,persisted,{"retained_disposition":{"ref":"invalid","sha256":"0"*64}})
                                with self.assertRaises(CheckError):
                                    retained_binding(root,persisted,{})
                                with self.assertRaises(CheckError):
                                    advance("cancelled","CANCELLED")
                                self.assertEqual((root/state_ref).read_bytes(),held_bytes)
                                retained=save(prefix+"stop-retained-disposition.json",
                                    interrupted(root,persisted,{})["retained_disposition"])
                                diagnostic=save(prefix+"stop-retained-interrupted.json",
                                    interrupted(root,persisted,{"retained_disposition":retained})["diagnostic"])
                                resolved=save(prefix+"stop-retained-resolution.json",
                                    interrupted(root,persisted,{"diagnostic":diagnostic,
                                                               "retained_disposition":retained})["resolution"])
                                request={"diagnostic":diagnostic,"resolution":resolved,
                                         "retained_disposition":retained}
                                committed=publish_update(root,state_ref,sha256(held_bytes),"interrupted",request)
                                self.assertFalse(committed["ordinary_success"])
                                persisted=json.loads((root/state_ref).read_bytes())
                                self.assertIsNone(persisted["execution"]["project_knowledge"]["outstanding_boundary"])
                                self.assertEqual(source_path.read_bytes(),changed_bytes)
                                self.assertEqual(persisted["metadata"]["raw_context"]["agent_outputs"],outputs)
                                ordinary=copy.deepcopy(persisted)
                                ordinary["execution"]["blocker"]={"resume_target":stage,
                                    "reason":"retained partial cancellation fixture"}
                                ordinary_update(ordinary,"stop-retained-blocker")
                                advance("blocked","BLOCKED",recovery_resolution=resolved)
                                advance("cancelled","CANCELLED")
                                self.assertEqual(persisted["status"],"cancelled")
                                self.assertEqual(historical(root,persisted)["resolution_count"],2)
                                terminal_bytes=(root/state_ref).read_bytes()
                                release=save(prefix+"stop-retained-release.json",
                                    retained_binding(root,persisted,{})["diagnostic"])
                                ws.write(source,"changed after retained disposition")
                                with self.assertRaisesRegex(CheckError,"Retained workspace changed"):
                                    retained_binding(root,persisted,{})
                                self.assertEqual((root/state_ref).read_bytes(),terminal_bytes)
                                source_path.write_bytes(changed_bytes)
                                self.assertEqual(retained_binding(root,persisted,{})["diagnostic"],
                                                 json.loads((root/release["ref"]).read_bytes()))
                                for outcome in ("binding_recovered","binding_already_recovered"):
                                    self.assertEqual(recover_binding(root,state_ref,sha256(terminal_bytes),
                                        {"diagnostic":release})["outcome"],outcome)
                                self.assertEqual((root/state_ref).read_bytes(),terminal_bytes)
                                self.assertIsNone(current_binding(root,workflow))
                                self.assertEqual(source_path.read_bytes(),changed_bytes)
                                self.assertEqual((root/state_ref).read_bytes(),terminal_bytes)
                                self.assertEqual(source_path.read_bytes(),changed_bytes)
                                return
                            diagnostic=save(prefix+"stop-interrupted.json",interrupted(root,persisted,{})["diagnostic"])
                            resolved=save(prefix+"stop-resolution.json",interrupted(root,persisted,{"diagnostic":diagnostic})["resolution"])
                            recovery_request={"diagnostic":diagnostic,"resolution":resolved}
                            committed=publish_update(root,state_ref,sha256(original),"interrupted",recovery_request)
                            self.assertFalse(committed["ordinary_success"])
                            persisted=json.loads((root/state_ref).read_text(encoding="utf-8"))
                            self.assertEqual(persisted["metadata"]["raw_context"]["agent_outputs"],outputs)
                            self.assertIsNone(persisted["execution"]["project_knowledge"]["outstanding_boundary"])
                            with self.assertRaises(CheckError):
                                publish_update(root,state_ref,sha256(original),"interrupted",recovery_request)
                            ordinary=copy.deepcopy(persisted)
                            ordinary["execution"]["blocker"]={"resume_target":stage,"reason":"verified interrupted stop fixture"}
                            ordinary_update(ordinary,"stop-interrupted-blocker")
                            advance("blocked","BLOCKED",recovery_resolution=resolved)
                            advance("cancelled","CANCELLED")
                            self.assertEqual(persisted["status"],"cancelled")
                            self.assertEqual(persisted["metadata"]["raw_context"]["agent_outputs"],outputs)
                            self.assertEqual(historical(root,persisted)["resolution_count"],2)
                            terminal_bytes=(root/state_ref).read_bytes()
                            release=save(prefix+"stop-terminal-release.json",retained_binding(root,persisted,{})["diagnostic"])
                            for outcome in ("binding_recovered","binding_already_recovered"):
                                self.assertEqual(recover_binding(root,state_ref,sha256(terminal_bytes),{"diagnostic":release})["outcome"],outcome)
                                self.assertEqual((root/state_ref).read_bytes(),terminal_bytes)
                            self.assertIsNone(current_binding(root,workflow))
                            return
                        with self.assertRaisesRegex(CheckError,"observed native terminal"):
                            interrupted(root,persisted,{})
                        with self.assertRaises(CheckError):
                            advance("implementation_ready","TESTING")
                        # No native terminal, no core resolution or owner retirement.
                        self.assertEqual((root/state_ref).read_bytes(),original)
                        self.assertEqual(kstop["outstanding_boundary"],active)
                        self.assertEqual(kstop["dispatch_claim"],claim)
                        return
                    # Signed recovery modes stage their own unknown/started native chain below; a pre-recorded completed chain would hide it.
                    observation=None
                    parent_context=None
                    if s_guard:
                        observation=guard_native(active,boundary,agent,did,"read" if review else "write",
                            verification if agent=="tester" else source,correction=None)
                        persisted=json.loads((root/state_ref).read_text(encoding="utf-8"))
                        claim=persisted["execution"]["project_knowledge"]["dispatch_claim"]
                        parent_context, observation = observation, None
                    elif harness_lifecycle or s_profile:
                        observation=harness_native(active,boundary,claim,
                            action="read" if review else "write",
                            action_path=verification if agent=="tester" else source,
                            late=harness_indexed_uncorrectable=="receipt" and stage=="IMPLEMENTATION",
                            terminal=not (owner_recovery=="sealed" and stage=="TESTING"),
                            terminal_status="failed" if s_infrastructure else "completed")
                        if s_profile:
                            # The retained `<dispatch>-context.json` serves correction; S finalization carries none.
                            parent_context, observation = observation, None
                    elif active_v6 and not (owner_recovery and owner_recovery!="sealed" and not local_operator):
                        admission=save(lifecycle_ref(workflow,active,"admitted"),{
                            "contract":"knowledge-core-native-admission/v1","workflow_id":workflow,
                            "boundary":active,"claim":claim,"dispatch_id":did,"role":agent,"state":stage,
                            "owner":owner,"tool_call_id":did,"index":0})
                        started=save(lifecycle_ref(workflow,active,"started"),{
                            "contract":"knowledge-core-native-start/v1","admission":admission,
                            "child_id":did,"session_sha256":"b"*64})
                        if not (owner_recovery=="sealed" and stage=="TESTING"):
                            save(lifecycle_ref(workflow,active,"terminal"),{
                                "contract":"knowledge-core-native-terminal/v1","admission":admission,
                                "started":started,"child_id":did,"session_sha256":"b"*64,"status":"failed" if (full_matrix and not success and review) else "completed"})
                    if s_infrastructure:
                        # S signed infrastructure absence: an actually claimed mutation whose native execution failed,
                        # no return/seal/partial delta/owner retirement. Three attempts: initial, infrastructure, task retry.
                        from knowledge_retry_policy import verified_state_view
                        from knowledge_infrastructure_evidence import CONTRACT as INFRA
                        import base64
                        self.assertEqual((stage, owner_recovery), ("PREPARE_CODEBASE", "sealed"))
                        slot = boundary["slot_id"]
                        def spent(**expected):
                            current = json.loads((root/state_ref).read_text(encoding="utf-8"))
                            row = verified_state_view(root, current)["correction"]["slot_spend"].get(slot, {})
                            self.assertEqual({key: row.get(key, 0) for key in expected}, expected)
                        self.assertEqual(boundary["retry_reservation"]["category"], {1: "initial", 2: "infrastructure", 3: "task_retry"}[attempt])
                        persisted = json.loads((root/state_ref).read_text(encoding="utf-8"))
                        k = persisted["execution"]["project_knowledge"]
                        spent(dispatches=attempt, executions={1: 0, 2: 0, 3: 1}[attempt], reserved=1,
                              infrastructure=int(attempt >= 2), task_retries=int(attempt == 3), corrections=0)
                        req_interrupt = {}
                        if attempt == 1:
                            observed = save(prefix+"infra-source.json", {"fixture": "independent provider outage before task work"})
                            statement = {"contract": INFRA, "workflow_id": workflow, "authority": k["recovery_authority"],
                                "boundary": active, "claim": claim, "dispatch_id": did, "intent_digest": boundary["intent_digest"],
                                "native_owner": owner, "native_lifecycle": recovery_status(root, persisted)["native_lifecycle"],
                                "baseline": boundary["baseline"], "cause": "provider_unavailable", "source_evidence": [observed],
                                "task_execution_absent": True, "workspace_unchanged": True, "transient": True}
                            sign_script = ("const c=require('node:crypto'),fs=require('node:fs');const v=JSON.parse(fs.readFileSync(0,'utf8'));"
                                "const key=c.createPrivateKey({key:Buffer.from(v.key,'base64'),format:'der',type:'pkcs8'});"
                                "process.stdout.write(c.sign(null,Buffer.from(v.statement,'base64'),key).toString('base64'));")
                            def sign_infra(value, private=keys["priv"]):
                                encoded = base64.b64encode(canonical_bytes(value)).decode("ascii")
                                proc = subprocess.run(["node", "-e", sign_script], input=json.dumps({"key": private, "statement": encoded}),
                                                      capture_output=True, text=True, check=True)
                                return {"statement": encoded, "signature": proc.stdout}
                            stranger = json.loads(subprocess.run(["node", "-e",
                                "const c=require('node:crypto');const k=c.generateKeyPairSync('ed25519');"
                                "process.stdout.write(JSON.stringify({priv:k.privateKey.export({format:'der',type:'pkcs8'}).toString('base64')}));"],
                                capture_output=True, text=True, check=True).stdout)
                            good = sign_infra(statement)
                            tampered = ("A" if good["signature"][0] != "A" else "B") + good["signature"][1:]
                            rejected = {"foreign dispatch": sign_infra({**statement, "dispatch_id": "foreign"}),
                                        "wrong signer": sign_infra(statement, stranger["priv"]),
                                        "altered signature": {**good, "signature": tampered}}
                            for label, envelope in rejected.items():
                                pointer_ = save(prefix+label.replace(" ", "-")+"-infra.json", envelope)
                                state_before = (root/state_ref).read_bytes()
                                with self.assertRaises(CheckError, msg=label):
                                    interrupted(root, persisted, {"infrastructure_evidence": pointer_})
                                self.assertEqual((root/state_ref).read_bytes(), state_before, label)
                            proof = save(prefix+"infra.json", good)
                            req_interrupt["infrastructure_evidence"] = proof
                            # Workspace drift refuses; the exact bytes are restored before the positive path.
                            source_file = root/source
                            existed = source_file.exists()
                            original_source = source_file.read_bytes() if existed else None
                            ws.write(source, "unreconciled fixture mutation")
                            drift_state = (root/state_ref).read_bytes()
                            try:
                                with self.assertRaisesRegex(CheckError, "workspace delta"):
                                    interrupted(root, persisted, req_interrupt)
                                self.assertEqual((root/state_ref).read_bytes(), drift_state, "workspace drift must not touch authoritative state")
                            finally:
                                if existed:
                                    source_file.write_bytes(original_source)
                                else:
                                    source_file.unlink()
                        proposed = interrupted(root, persisted, req_interrupt)
                        req_interrupt["diagnostic"] = save(prefix+"interrupted.json", proposed["diagnostic"])
                        resolved = interrupted(root, persisted, req_interrupt)["resolution"]
                        self.assertEqual((resolved["contract"], resolved["outcome"], resolved["return_disposition"]),
                                         ("knowledge-core-resolution/v2", "interrupted", "not_delivered"))
                        self.assertEqual(resolved["native_lifecycle"]["status"], "failed")
                        # The exact native chain: each phase names its retained record, and the terminal one failed.
                        for phase_key, phase_name in (("admission", "admitted"), ("started", "started"), ("terminal", "terminal")):
                            ref_ = lifecycle_ref(workflow, active, phase_name)
                            self.assertEqual(resolved["native_lifecycle"][phase_key], {"ref": ref_, "sha256": sha256((root/ref_).read_bytes())}, phase_key)
                        self.assertEqual(json.loads((root/lifecycle_ref(workflow, active, "terminal")).read_text(encoding="utf-8"))["status"], "failed")
                        if attempt == 1:
                            self.assertEqual(resolved["infrastructure_evidence"], proof)
                            signed = json.loads(base64.b64decode(json.loads((root/proof["ref"]).read_text(encoding="utf-8"))["statement"]))
                            self.assertEqual(signed["native_lifecycle"], resolved["native_lifecycle"])
                            self.assertEqual(signed["source_evidence"], [observed])
                        else:
                            self.assertNotIn("infrastructure_evidence", resolved)
                        resolution = save(prefix+"resolution.json", resolved)
                        req_interrupt["resolution"] = resolution
                        before = save(state_ref, persisted)
                        publish_update(root, state_ref, before["sha256"], "interrupted", req_interrupt)
                        published = (root/state_ref).read_bytes()
                        with self.assertRaises(CheckError):  # stale CAS: the pre-publication digest is no longer current
                            publish_update(root, state_ref, before["sha256"], "interrupted", req_interrupt)
                        self.assertEqual((root/state_ref).read_bytes(), published)
                        persisted = json.loads((root/state_ref).read_text(encoding="utf-8"))
                        # A verified absence releases only the execution reservation; an ordinary interruption consumes one.
                        spent(dispatches=attempt, executions={1: 0, 2: 1, 3: 2}[attempt], reserved=0,
                              infrastructure=int(attempt >= 2), task_retries=int(attempt == 3), corrections=0)
                        if attempt < 3:
                            continue
                        ordinary = copy.deepcopy(persisted)
                        ordinary["execution"]["blocker"] = {"resume_target": stage, "reason": "S signed infrastructure recovery"}
                        ordinary_update(ordinary, "s-infrastructure-blocker")
                        advance("preparation_blocked", "BLOCKED", recovery_resolution=resolution)
                        advance("cancelled", "CANCELLED")
                        self.assertEqual(historical(root, persisted)["resolution_count"], 3)
                        remove_git_dir(root/".git")
                        self.assertEqual(historical(root, persisted)["resolution_count"], 3)
                        # Independently retained source: corrupt it while the signed envelope stays intact and valid.
                        source_bytes = (root/observed["ref"]).read_bytes()
                        (root/observed["ref"]).write_bytes(source_bytes + b" tampered")
                        with self.assertRaises(CheckError, msg="corrupted retained source"):
                            historical(root, persisted)
                        (root/observed["ref"]).write_bytes(source_bytes)
                        self.assertEqual(historical(root, persisted)["resolution_count"], 3)
                        # The envelope itself is authenticated separately.
                        (root/proof["ref"]).write_bytes(b"{}")
                        with self.assertRaises(CheckError, msg="corrupted signed envelope"):
                            historical(root, persisted)
                        return
                    if owner_recovery and owner_recovery!="sealed" and local_operator:
                        self.assertEqual(stage,"PREPARE_CODEBASE")
                        family=self.local_claimed_family(root=root,ws=ws,save=save,workflow=workflow,folder=folder,
                            state_ref=state_ref,active=active,claim=claim,did=did,agent=agent,stage=stage,
                            source=source,dispatch=dispatch,status=owner_recovery)
                        persisted=family["persisted"]
                        if owner_recovery.startswith("bind_takeover"):
                            return
                        ordinary=copy.deepcopy(persisted)
                        ordinary["execution"]["blocker"]={"resume_target":stage,"reason":"local operator recovery fixture"}
                        ordinary_update(ordinary,"local-owner-recovery-blocker")
                        advance("preparation_blocked","BLOCKED",recovery_resolution=family["resolution"])
                        advance("cancelled","CANCELLED")
                        self.local_historical_audit(root=root,workflow=workflow,persisted=persisted,active=active,
                            declaration=family["declaration"],commit_path=family["commit_path"],historical=historical)
                        return
                    if owner_recovery and owner_recovery!="sealed":
                        self.assertEqual(stage,"PREPARE_CODEBASE")
                        persisted=json.loads((root/state_ref).read_text(encoding="utf-8"))
                        self.assertEqual(recovery_status(root,persisted)["status"],"unknown")
                        with self.assertRaisesRegex(CheckError,"observed native terminal"):
                            interrupted(root,persisted,{})
                        old="a"*64
                        parent=worker=None
                        if owner_recovery=="started":
                            admission=save(lifecycle_ref(workflow,active,"admitted"),{
                                "contract":"knowledge-core-native-admission/v1","workflow_id":workflow,
                                "boundary":active,"claim":claim,"dispatch_id":did,"role":agent,"state":stage,
                                "owner":old,"tool_call_id":"call","index":0})
                            started=save(lifecycle_ref(workflow,active,"started"),{
                                "contract":"knowledge-core-native-start/v1","admission":admission,
                                "child_id":"child","session_sha256":"b"*64})
                            parent=save(folder+"core-parent-live.json",{"contract":"knowledge-core-parent/v1",
                                "workflow_id":workflow,"owner":old,"state":stage,"role":agent,"entry":"fixture",
                                "claim":claim,"boundary":active,"id":"child","session_sha256":"b"*64,"call_id":"call"})
                            worker=save(folder+"core-delegated-writer-live.json",{"contract":"knowledge-core-delegated-writer/v1",
                                "workflow_id":workflow,"parent_id":"child","child_id":"child.worker","parent_tool_call_id":"nested",
                                "claim":claim,"allowed_paths":[source]})
                        ws.write(source,"abandoned partial mutation\n")
                        observation=observe(root,persisted,{"new_owner":"e"*64})
                        self.assertEqual(observation["native_lifecycle"]["status"],owner_recovery)
                        self.assertEqual(len(observation["markers"]),2 if parent else 0)
                        external=save(folder+"supervisor-evidence.json",{"fixture":"independent cessation source"})
                        statement={**observation,"reason":"fixture supervisor retired original execution",
                                   "cessation_evidence":[external],"all_execution_stopped":True,"restart_prevented":True}
                        def sign(v):
                            import base64
                            encoded=base64.b64encode(canonical_bytes(v)).decode("ascii")
                            proc=subprocess.run(["node","-e",
                                "const c=require('node:crypto'),fs=require('node:fs');const v=JSON.parse(fs.readFileSync(0,'utf8'));const key=c.createPrivateKey({key:Buffer.from(v.key,'base64'),format:'der',type:'pkcs8'});process.stdout.write(c.sign(null,Buffer.from(v.statement,'base64'),key).toString('base64'));"],
                                input=json.dumps({"key":keys["priv"],"statement":encoded}),capture_output=True,text=True,check=True)
                            return {"statement":encoded,"signature":proc.stdout}
                        proof_value=sign(statement)
                        proof=save(folder+"retirement.json",proof_value)
                        before=save(state_ref,persisted)
                        with self.assertRaisesRegex(CheckError,"baseline restoration"):
                            publish_update(root,state_ref,before["sha256"],"recover-owner",{"retirement":proof})
                        (root/source).unlink()
                        bad=save(folder+"bad-signature.json",{**proof_value,"signature":"A"*86+"=="})
                        with self.assertRaisesRegex(CheckError,"signature rejected"):
                            publish_update(root,state_ref,before["sha256"],"recover-owner",{"retirement":bad})
                        wrong=save(folder+"wrong-signed.json",sign({**statement,"old_owner":"c"*64}))
                        with self.assertRaisesRegex(CheckError,"differs from actual"):
                            publish_update(root,state_ref,before["sha256"],"recover-owner",{"retirement":wrong})
                        self.assertEqual(current_binding(root,workflow)["session_sha256"],old)
                        with patch("knowledge_owner_recovery.cleanup",side_effect=OSError("fixture crash")):
                            # Post-CAS cleanup crash is committed and reported as cleanup_pending (baseline publish contract).
                            crashed=publish_update(root,state_ref,before["sha256"],"recover-owner",{"retirement":proof})
                        self.assertEqual(crashed["outcome"],"owner_recovered")
                        self.assertTrue(crashed["cleanup_pending"])
                        self.assertEqual(crashed["publication_status"],"committed")
                        persisted=json.loads((root/state_ref).read_text(encoding="utf-8"))
                        self.assertEqual(current_binding(root,workflow)["session_sha256"],"e"*64)
                        self.assertEqual(current_binding(root,workflow,raw=True)["session_sha256"],old)
                        if parent:
                            self.assertTrue((root/parent["ref"]).exists())
                        before=save(state_ref,persisted)
                        published=publish_update(root,state_ref,before["sha256"],"recover-owner-cleanup",{"retirement":proof})
                        self.assertEqual(published["outcome"],"owner_recovery_cleanup")
                        if parent:
                            self.assertFalse((root/parent["ref"]).exists())
                            self.assertFalse((root/worker["ref"]).exists())
                        self.assertFalse((root/lifecycle_ref(workflow,active,"terminal")).exists())
                        k=persisted["execution"]["project_knowledge"]
                        resolution=k["boundary_history"][-1]
                        value=json.loads((root/resolution["ref"]).read_text(encoding="utf-8"))
                        self.assertEqual(value["native_lifecycle"]["status"],owner_recovery)
                        self.assertEqual(value["external_cessation"],proof)
                        self.assertIsNone(value["return"])
                        self.assertEqual(k["results"],[])
                        if legacy_signed_lease:
                            from knowledge_owner_recovery import retirement, verify_abandoned
                            import knowledge_worktree as legacy_worktree
                            legacy = {**statement, "lease": {
                                "ref": legacy_worktree.REF,
                                "sha256": sha256(canonical_bytes(legacy_worktree.identity(workflow, active)))}}
                            for label, lease in (("valid", legacy["lease"]),
                                                 ("wrong hash", {**legacy["lease"], "sha256": "0"*64})):
                                with self.subTest(legacy_signed_lease=label):
                                    signed_value = save(folder+"legacy-lease-"+label.replace(" ", "-")+".json",
                                                        sign({**legacy, "lease": lease}))
                                    legacy_k = copy.deepcopy(k)
                                    legacy_k["owner_transfers"] = [signed_value]
                                    legacy_entry = {**value, "external_cessation": signed_value}
                                    retained = retirement(root, workflow, legacy_k, signed_value, historical=True)
                                    self.assertEqual(retained["contract"], "knowledge-core-owner-retirement/v1")
                                    self.assertEqual(retained["lease"], lease)
                                    if label == "valid":
                                        verify_abandoned(root, workflow, legacy_k, boundary, legacy_entry, historical=True)
                                    else:
                                        with self.assertRaisesRegex(CheckError, "Signed retirement lease differs from original boundary"):
                                            verify_abandoned(root, workflow, legacy_k, boundary, legacy_entry, historical=True)
                        idle={**observe(root,persisted,{"new_owner":"f"*64}),"reason":"fixture idle owner retirement",
                              "cessation_evidence":[external],"all_execution_stopped":True,"restart_prevented":True}
                        recycled=save(folder+"recycled-owner.json",sign({**idle,"new_owner":old}))
                        before=save(state_ref,persisted)
                        with self.assertRaisesRegex(CheckError,"Expected distinct actual new main session path digest"):
                            publish_update(root,state_ref,before["sha256"],"recover-owner",{"retirement":recycled})
                        idle_proof=save(folder+"idle-retirement.json",sign(idle))
                        self.assertEqual(publish_update(root,state_ref,before["sha256"],"recover-owner",{"retirement":idle_proof})["outcome"],"owner_recovered")
                        persisted=json.loads((root/state_ref).read_text(encoding="utf-8"))
                        self.assertEqual(current_binding(root,workflow)["session_sha256"],"f"*64)
                        retry=copy.deepcopy(dispatch);retry["dispatch_id"]="prep-retry"
                        retry_ref=save(folder+"retry-dispatch.json",retry)
                        attempt=prepare(root,persisted,{"dispatch":retry_ref,"allowed_paths":[source]})["boundary"]
                        self.assertEqual(attempt["attempt"],2)
                        self.assertEqual(attempt["native_owner"],"f"*64)
                        self.assertEqual(attempt["owner_epoch"],2)
                        ordinary=copy.deepcopy(persisted)
                        ordinary["execution"]["blocker"]={"resume_target":stage,"reason":"signed retirement fixture"}
                        ordinary_update(ordinary,"owner-recovery-blocker")
                        advance("preparation_blocked","BLOCKED",recovery_resolution=resolution)
                        advance("cancelled","CANCELLED")
                        self.assertEqual(historical(root,persisted)["resolution_count"],1)
                        terminal_state=save(state_ref,persisted)
                        diag=save(folder+"retired-binding.json",retained_binding(root,persisted,{})["diagnostic"])
                        self.assertEqual(publish_update(root,state_ref,terminal_state["sha256"],"recover-binding",{"diagnostic":diag})["outcome"],"binding_recovered")
                        # CR-001: this signed branch returns early, so the end-of-run full CLI never runs for it.
                        # Run the actual full validator and knowledge verify on this valid signed CANCELLED
                        # terminal state before the destructive tamper assertions below.
                        terminal_validator=subprocess.run([sys.executable,str(REPO_ROOT/".agents/scripts/validate_runtime_state.py"),"--root",str(root),"--state",state_ref],capture_output=True,text=True)
                        self.assertEqual(terminal_validator.returncode,0,terminal_validator.stdout+terminal_validator.stderr)
                        terminal_verify=subprocess.run([sys.executable,str(REPO_ROOT/".agents/scripts/knowledge_runtime.py"),"--root",str(root),"--state",state_ref,"--phase","verify"],capture_output=True,text=True)
                        self.assertEqual(terminal_verify.returncode,0,terminal_verify.stdout+terminal_verify.stderr)
                        print("SIGNED_TERMINAL_CLI owner_recovery=%s validate_exit=%d verify_exit=%d validate_out=%r verify_out=%r"%(
                            owner_recovery,terminal_validator.returncode,terminal_verify.returncode,
                            terminal_validator.stdout.strip()[-200:],terminal_verify.stdout.strip()[-200:]),file=sys.stderr)
                        remove_git_dir(root/".git")
                        self.assertEqual(historical(root,persisted)["resolution_count"],1)
                        from knowledge_owner_recovery import snapshot_ref
                        authority_ref=persisted["execution"]["project_knowledge"]["recovery_authority"]
                        authority_value=json.loads((root/authority_ref["ref"]).read_text(encoding="utf-8"))
                        for kind,digest in (("binding",authority_value["binding_sha256"]),
                                            ("state",statement["state_sha256"]),
                                            ("state",idle["state_sha256"])):
                            target=root/snapshot_ref(workflow,kind,digest)["ref"]
                            original_bytes=target.read_bytes()
                            target.write_bytes(b"{}")
                            with self.assertRaises(CheckError):
                                historical(root,persisted)
                            target.write_bytes(original_bytes)
                            self.assertEqual(historical(root,persisted)["resolution_count"],1)
                        (root/proof["ref"]).write_bytes(b"{}")
                        with self.assertRaises(CheckError):
                            historical(root,persisted)
                        return
                    if (reject_review and review) or (reject_mutation and stage=="IMPLEMENTATION"):
                        from knowledge_return_rejection import proposal as reject_proposal
                        persisted=json.loads((root/state_ref).read_text(encoding="utf-8"))
                        raw_ref=prefix+"malformed-return.txt"
                        if reject_mutation=="context" and not review:
                            value=build_result(root,workflow_id=workflow,dispatch_id=did,agent=agent,
                                executor_agent=agent,current_state=stage,variant=variant,proposed_event=event,changed_paths=[])
                            value["result"]["impact_handoff"]["changed_files"]=[]
                            value["context_preflight"]["role_instruction"]="wrong-role.md"
                            raw=save(raw_ref,value)
                        else:
                            ws.write(raw_ref,"fixture malformed terminal return")
                            raw={"ref":raw_ref,"sha256":sha256((root/raw_ref).read_bytes())}
                        evidence=build_evidence(dispatch_id=did,method="tool_history" if review else "baseline_comparison",
                            mutation_observed=False,baseline_ref=None if review else request["baseline"]["ref"],
                            actual_changed_paths=[],gate_paths_read=[GATE])
                        ordinary=save(prefix+"reject-ordinary.json",evidence)
                        code,checker,_=build_report(argparse.Namespace(dispatch=dispatch_ref["ref"],result=raw_ref,boundary_evidence=ordinary["ref"]),root)
                        self.assertNotEqual(code,0)
                        checker_ref=save(prefix+"reject-checker.json",checker)
                        req_reject={"raw_return":raw,"ordinary_evidence":ordinary,"checker":checker_ref,
                                    "correction_unavailable_reason":"Fixture has no structured result to correct"}
                        before=save(state_ref,persisted)
                        invalid_evidence=save(prefix+"reject-scope-violation.json",{**evidence,"out_of_scope_paths":["src/foreign.py"]})
                        with self.assertRaisesRegex(CheckError,"scope findings"):
                            reject_proposal(root,persisted,{**req_reject,"ordinary_evidence":invalid_evidence})
                        if review:
                            invalid_evidence=save(prefix+"reject-review-write.json",{**evidence,"mutation_observed":True})
                            with self.assertRaisesRegex(CheckError,"no observed mutation"):
                                reject_proposal(root,persisted,{**req_reject,"ordinary_evidence":invalid_evidence})
                        else:
                            source_path=root/source
                            original_source=source_path.read_bytes() if source_path.exists() else None
                            try:
                                ws.write(source,"fixture delta\n")
                                with self.assertRaisesRegex(CheckError,"unresolved workspace delta"):
                                    reject_proposal(root,persisted,req_reject)
                            finally:
                                if original_source is None:
                                    source_path.unlink()
                                else:
                                    source_path.write_bytes(original_source)
                        terminal_path=root/lifecycle_ref(workflow,active,"terminal")
                        terminal_bytes=terminal_path.read_bytes()
                        terminal_path.unlink()
                        try:
                            with self.assertRaises(CheckError):
                                reject_proposal(root,persisted,req_reject)
                        finally:
                            terminal_path.write_bytes(terminal_bytes)
                        self.assertEqual(sha256((root/state_ref).read_bytes()),before["sha256"])
                        with self.assertRaises(CheckError):
                            publish_update(root,state_ref,before["sha256"],"index-result",{"return":raw,"ordinary_evidence":ordinary,"acceptance":checker_ref})
                        self.assertEqual(sha256((root/state_ref).read_bytes()),before["sha256"])
                        diagnostic=reject_proposal(root,persisted,req_reject)["diagnostic"]
                        self.assertEqual(diagnostic["category"],"evidence_invalid" if reject_mutation=="context" and not review else "contract_violation")
                        req_reject["diagnostic"]=save(prefix+"reject-diagnostic.json",diagnostic)
                        req_reject["resolution"]=save(prefix+"reject-resolution.json",reject_proposal(root,persisted,req_reject)["resolution"])
                        old_cycle=persisted["execution"]["review_cycle"]
                        result=publish_update(root,state_ref,before["sha256"],"reject-return",req_reject)
                        self.assertEqual(result["outcome"],"return_rejected")
                        persisted=json.loads((root/state_ref).read_text(encoding="utf-8"))
                        self.assertEqual(persisted["execution"]["review_cycle"],old_cycle)
                        self.assertFalse(any(e.get("dispatch_id")==did for e in persisted["metadata"]["raw_context"]["agent_outputs"]))
                        ordinary_state=copy.deepcopy(persisted)
                        ordinary_state["execution"]["blocker"]={"resume_target":stage,"reason":"Invalid terminal return; recorded blocker"}
                        ordinary_update(ordinary_state,"rejected-return-blocker")
                        with self.assertRaises(CheckError):
                            advance("blocked","BLOCKED")
                        advance("blocked","BLOCKED",recovery_resolution=req_reject["resolution"])
                        advance("cancelled","CANCELLED")
                        self.assertEqual(historical(root,persisted)["resolution_count"],4 if review else 2)
                        return
                    changed = []
                    if success and not review and not (stage=="TESTING" and (reject_artifact in (True,"dependency","projection") or sealed_recovery or owner_recovery=="sealed")):
                        target = verification if agent == "tester" else (
                            remediation_source if expand_scope and stage=="REMEDIATION" else source)
                        if logical_staging and stage=="IMPLEMENTATION" and not (early_unit or early_peer):
                            target=(later_source if later_first or later_peer else
                                    source if logical_staging=="skip_frontier" and post_unit else expanded_source)
                        ws.write(target, did+"\n")
                        changed = [target]
                        if capture=="greenfield" and stage=="IMPLEMENTATION" and not (early_unit or early_peer or post_unit):
                            ws.write(INDEX,INDEX_HEAD+f"| {REFUND} | {doc} | {sources} |\n")
                            ws.write(doc,f"# Refund fixture\n\nChange {workflow}. [history](../../../.agents/plans/b07/)\n")
                            changed+=knowledge_paths
                    if logical_staging=="shared" and stage=="IMPLEMENTATION" and not early_unit:
                        # Failed and successful writers both advance the shared file.
                        ws.write(source,did+" shared\n")
                        changed.append(source)
                    if (post_unit or early_peer) and not success:
                        # Failed successor changes actual shared bytes but
                        # cannot complete the unit or enlarge debt authority.
                        shared_path=(source if early_peer or logical_staging=="skip_frontier" else
                                     later_source if later_peer else expanded_source)
                        ws.write(shared_path,did+" failed shared\n")
                        changed.append(shared_path)
                    payload = build_result(root, workflow_id=workflow, dispatch_id=did, agent=agent,
                        executor_agent=agent, current_state=stage, variant=variant, proposed_event=event, changed_paths=changed)
                    payload["context_preflight"]["role_instruction"] = f".agents/agent_instructions/{agent}.md"
                    if harness_lifecycle:
                        payload["context_preflight"].update(resolved_model=MODEL,authoritative_gate=selected_gate(root,MODEL))
                    if variant == "implementer.prepare":
                        manifest = save(prefix+"manifest.json", {"targets": []}) if success else None
                        payload["result"] = {"codebase_preparation_manifest_ref": manifest["ref"] if manifest else None,
                            "compile_validation": {"commands": ["fixture compile"] if success else [],
                                                   "result": "passed" if success else "blocked", "mode": "executed"}}
                        if lifecycle and success:
                            compile=save(prefix+"compile.json",payload["result"]["compile_validation"])
                            identity={"path":plan,"sha256":intent["knowledge_intent"]["plan_digest"]}
                            manifest=save(prefix+"manifest.json",{"workflow_id":workflow,"implementation_plan_ref":identity,
                                "entries":[{"surface_id":"fixture-surface","path":source,"signature":"fixture surface"}],"gaps":[],
                                "compile_validation_ref":{"path":compile["ref"],"plan_snapshot_ref":identity}})
                            payload["result"]["codebase_preparation_manifest_ref"]=manifest["ref"]
                    elif variant == "tester.pre":
                        manifest = save(prefix+"manifest.json", {"entries": []}) if success else None
                        if lifecycle:
                            ref=folder+"pre-test-report.md"
                            manifest=save(prefix+"manifest.json",{"workflow_id":workflow,
                                "verification_plan_ref":persisted["artifacts"]["verification_plan"],
                                "source_snapshot_ref":folder+"pre-baseline.json",
                                "entries":[{"artifact_id":"A1","requirement_or_case_ids":["REQ-001","VP-001"]}]})
                            ws.write(ref,"\x60\x60\x60yaml\npre_test_report:\n  status: "+("ready" if success else "failed")+"\n  cycle_token: "+token+
                                "\n  pre_test_execution_plan_ref: "+folder+"pre-plan.json\n  manifest_ref: "+manifest["ref"]+
                                "\n  source_snapshot_ref: "+folder+"pre-baseline.json\n  observations:\n    - artifact_id: A1\n      requirement_or_case_ids: [REQ-001, VP-001]\n      observation: passed\n  blockers: "+
                                ("[]\n" if success else ("\n    - classification: environment_or_tooling\n      detail: fixture environment unavailable\n" if full_matrix else "\n    - classification: verification_plan_gap\n      detail: fixture scope gap\n"))+"\x60\x60\x60\n")
                            report={"ref":ref}
                        else:
                            report = save(prefix+"pre-report.json", {"status": "ready"}) if success else None
                        payload["result"] = {"pre_test_report": {"status": "ready" if success else ("failed" if lifecycle else "blocked"),
                            "cycle_token": token, "report_ref": report["ref"] if report else None,
                            "manifest_ref": manifest["ref"] if manifest else None}}
                    elif variant == "tester.verify":
                        # Non-lifecycle compatibility fixtures intentionally have no
                        # canonical implementation report or final report case rows.
                        case_results=[{"case_id":"VP-001","result":"passed","evidence_mode":"executed",
                                       "evidence_refs":[persisted["artifacts"]["implementation_report"]]}] if lifecycle else []
                        if (tester_facade or publisher_s2) and success:
                            # Separate case evidence from the input/source-change
                            # pin, so POST probes exercise output dependencies.
                            post_case_evidence=save(prefix+"case-evidence.json",{"case_id":"VP-001","result":"passed"})
                            case_results[0]["evidence_refs"]=[post_case_evidence["ref"]]
                        report = save(folder+"test-report.json",{"status":"passed","cycle_token":token,
                            "verification_plan_ref":persisted["artifacts"]["verification_plan"],
                            "test_execution_plan_ref":folder+"test-plan.json",
                            "source_change_ref":persisted["artifacts"]["implementation_report"],
                            "testing_source_state":persisted["testing"]["source_state"],
                            "case_results":case_results,
                            "conclusion":{"result":"passed","blocking_failures":[]},"failures":[]}) if lifecycle else (
                                save(prefix+"test-report.json", {"status": "passed"}) if success else None)
                        if (harness_post_retry or full_matrix or publisher_s2 == "review_failure") and not success:
                            value=json.loads((root/report["ref"]).read_bytes())
                            value.update(status="blocked",case_results=[],
                                conclusion={"result":"blocked","blocking_failures":["fixture runner unavailable"]},
                                failures=[{"classification":"environment_or_tooling","probable_cause":"fixture runner unavailable"}])
                            report=save(report["ref"],value)
                        if s_deferral and stage=="TESTING":
                            # Each verdict is derived from really executing a failing fixture check; its output is the evidence.
                            executed_rows=[]
                            for case in ("VP-001","VP-002"):
                                check=subprocess.run([sys.executable,"-c","assert 1 == 2, 'fixture check "+case+" fails'"],
                                                     capture_output=True,text=True)
                                ws.write(folder+case+"-check-output.log","exit="+str(check.returncode)+"\n"+check.stdout+check.stderr)
                                executed_rows.append({"case_id":case,"result":"passed" if check.returncode==0 else "failed",
                                    "evidence_mode":"executed","evidence_refs":[folder+case+"-check-output.log"]})
                            self.assertEqual([row["result"] for row in executed_rows],["failed","failed"])
                            failed_report=json.loads((root/report["ref"]).read_bytes())
                            failed_report.update(status="failed", case_results=executed_rows,
                                conclusion={"result":"failed","blocking_failures":[]},
                                failures=[{"case_id":case,"classification":"test_artifact","stack_trace_ref":folder+case+"-check-output.log",
                                           "probable_cause":"fixture check "+case+" exits nonzero"} for case in ("VP-001","VP-002")])
                            report=save(report["ref"],failed_report)
                        payload["result"] = {"test_report": {"status": "failed" if (s_deferral and stage=="TESTING") else "passed" if success else "blocked",
                            "cycle_token": token, "report_ref": report["ref"] if report else None}}
                    elif review:
                        payload["result"] = {"review_summary": {"assessment": "no blocking findings" if success else "block"},
                            "review_findings": [], "documentation_comment_findings": []}
                        if event=="findings_found":
                            payload["result"]["review_summary"]["assessment"]="needs changes"
                            payload["result"]["review_findings"]=[{"id":"CR-001","level":"High","title":"Fixture finding",
                                "issue_description":"fixture issue","side_effect":"fixture", "position":verification if remediation=="test" else (remediation_source if expand_scope else source),
                                "evidence":"fixture evidence","fix_suggestion":"fixture repair","confidence":"high",
                                "suggested_owner":"tester" if remediation=="test" else "implementer"}]
                    else:
                        payload["result"]["compile_validation"]["result"] = "passed" if success else "failed"
                        payload["result"]["impact_handoff"]["changed_files"] = changed
                    ret = save(prefix+"return.json", payload)
                    ordinary = save(prefix+"ordinary.json", build_evidence(dispatch_id=did,
                        method="tool_history" if review else "baseline_comparison", mutation_observed=False,
                        baseline_ref=None if review else request["baseline"]["ref"], actual_changed_paths=changed,
                        gate_paths_read=[GATE]))
                    if harness_indexed_uncorrectable and stage=="IMPLEMENTATION":
                        import knowledge_return_correction as correction
                        receipt_violation=harness_indexed_uncorrectable=="receipt"
                        if not receipt_violation:
                            malformed=copy.deepcopy(payload)
                            malformed.pop("executor_agent")
                            ret=save(ret["ref"],malformed)
                        code, checker, _=build_report(argparse.Namespace(dispatch=dispatch_ref["ref"],
                            result=ret["ref"],boundary_evidence=ordinary["ref"],context_observation=observation["ref"]),root)
                        self.assertNotEqual(code,0,checker)
                        self.assertEqual(checker["schema"]["outcome"],"valid" if receipt_violation else "invalid")
                        if receipt_violation:
                            self.assertIn("gate_read_after_work",str(checker))
                        acceptance=save(prefix+"invalid-acceptance.json",checker)
                        persisted=json.loads((root/state_ref).read_bytes())
                        indexed={"result_contract":"result-contract/v1","dispatch_id":did,"agent":agent,
                                 "variant":variant,"result_ref":ret["ref"],"acceptance_ref":acceptance["ref"]}
                        if not receipt_violation:
                            candidate=copy.deepcopy(persisted)
                            candidate["metadata"]["raw_context"]["agent_outputs"].append(indexed)
                            ordinary_update(candidate,"indexed-malformed-return")
                        request={"raw_return":ret,"ordinary_evidence":ordinary,
                            "context_observation":observation,"reason":"fixture receipt violation" if receipt_violation else "fixture indexed malformed return"}
                        before=(root/state_ref).read_bytes()
                        with self.assertRaises(CheckError) as refused:
                            correction.prepare(root,persisted,request)
                        self.assertEqual(refused.exception.code,
                            "correction_preflight_invalid" if receipt_violation else "correction_ineligible")
                        self.assertEqual((root/state_ref).read_bytes(),before)
                        proposal=correction.uncorrectable(root,persisted,request)
                        if receipt_violation:
                            self.assertNotIn("indexed_return",proposal["diagnostic"])
                        else:
                            self.assertEqual(proposal["diagnostic"]["indexed_return"]["entry"],indexed)
                        resolution=save(prefix+"uncorrectable-resolution.json",proposal["resolution"])
                        result=publish_update(root,state_ref,sha256((root/state_ref).read_bytes()),
                            "uncorrectable",{**request,"resolution":resolution})
                        self.assertFalse(result["ordinary_success"])
                        persisted=json.loads((root/state_ref).read_bytes())
                        if receipt_violation:
                            self.assertFalse(any(row.get("dispatch_id")==did for row in persisted["metadata"]["raw_context"]["agent_outputs"]))
                        else:
                            self.assertIn(indexed,persisted["metadata"]["raw_context"]["agent_outputs"])
                        self.assertIsNone(persisted["execution"]["project_knowledge"]["outstanding_boundary"])
                        candidate=copy.deepcopy(persisted)
                        candidate["execution"]["blocker"]={"resume_target":"IMPLEMENTATION","reason":request["reason"]}
                        ordinary_update(candidate,"uncorrectable-blocker")
                        advance("blocked","BLOCKED",recovery_resolution=resolution)
                        advance("cancelled","CANCELLED")
                        self.assertEqual(historical(root,persisted)["resolution_count"],2)
                        altered=copy.deepcopy(persisted)
                        if receipt_violation:
                            altered["metadata"]["raw_context"]["agent_outputs"].append(indexed)
                        else:
                            altered["metadata"]["raw_context"]["agent_outputs"][-1]["acceptance_ref"]=ret["ref"]
                        with self.assertRaisesRegex(CheckError,"Historical recovery contradicts ordinary result index"):
                            historical(root,altered)
                        expected=sha256((root/state_ref).read_bytes())
                        diagnostic=save(prefix+"terminal-recovery.json",retained_binding(root,persisted,{})["diagnostic"])
                        self.assertEqual(recover_binding(root,state_ref,expected,{"diagnostic":diagnostic})["outcome"],"binding_recovered")
                        return
                    if (harness_lifecycle and not harness_post_retry and closure_unindexed!="default" and stage=="IMPLEMENTATION") or (
                            s_profile and s_correct in ("IMPLEMENTATION","CODE_REVIEW") and stage==s_correct):
                        malformed=copy.deepcopy(payload)
                        malformed.pop("executor_agent")
                        original=save(ret["ref"],malformed)
                        persisted=json.loads((root/state_ref).read_bytes())
                        pins=None
                        if review:
                            # Reviewer correction pins the actual review report's findings, published in its own slot.
                            from knowledge_return_correction import S_FINDINGS, report_result, review_rows
                            report_ptr=save(prefix+"review-report.json",payload["result"])
                            candidate=copy.deepcopy(persisted)
                            candidate["artifacts"]["review_report"]=report_ptr["ref"]
                            ordinary_update(candidate,"review-correction-artifact-slot")
                            rows=[{**row,"evidence":[]} for row in review_rows(report_result((root/report_ptr["ref"]).read_bytes()))]
                            kreview=persisted["execution"]["project_knowledge"]
                            pins={"findings":save(prefix+"review-findings.json",{"contract":S_FINDINGS,"workflow_id":workflow,
                                "boundary":kreview["expected_review"],"claim":kreview["dispatch_claim"],"cycle":boundary["cycle"],
                                "report":report_ptr,"findings":rows})}
                        successor_return=harness_correction(boundary,claim,parent_context if s_profile else observation,ret["ref"],canonical_bytes(payload),
                            (root/ret["ref"]).read_bytes(),ordinary=ordinary,original=original,extra=pins)
                        ret=successor_return or {"ref":ret["ref"],"sha256":sha256((root/ret["ref"]).read_bytes())}
                    code, report, _ = build_report(argparse.Namespace(dispatch=dispatch_ref["ref"], result=ret["ref"],
                        boundary_evidence=ordinary["ref"],context_observation=observation["ref"] if observation else None), root)
                    self.assertEqual(code, 0, report)
                    acceptance = save(prefix+"acceptance.json", report)
                    persisted = json.loads((root / state_ref).read_text(encoding="utf-8"))
                    index_entry={"result_contract":"result-contract/v1","dispatch_id":did,"agent":agent,
                                 "variant":variant,"result_ref":ret["ref"],"acceptance_ref":acceptance["ref"]}
                    if (harness_lifecycle or s_correct is True) and not harness_post_retry and not harness_indexed_uncorrectable and closure_unindexed!="default" and stage=="PRE_IMPLEMENT_TESTING":
                        # Artifact slots are orchestrator-owned; publish them
                        # before correction but do not index the ordinary return.
                        candidate=copy.deepcopy(persisted)
                        candidate["artifacts"]["pre_test_report"]=payload["result"]["pre_test_report"]["report_ref"]
                        candidate["artifacts"]["base_spec_test_manifest"]=payload["result"]["pre_test_report"]["manifest_ref"]
                        ordinary_update(candidate,"pre-correction-artifact-slots")
                        artifact=persisted["artifacts"]["pre_test_report"]
                        correct=(root/artifact).read_bytes()
                        malformed=correct.replace(b"    - artifact_id: A1\n      requirement_or_case_ids: [REQ-001, VP-001]\n      observation: passed",
                            b"    - {artifact_id: A1, requirement_or_case_ids: [REQ-001, VP-001], observation: passed}")
                        self.assertNotEqual(malformed,correct)
                        (root/artifact).write_bytes(malformed)
                        if harness_correction_exhausted:
                            exhaust_pre_corrections(boundary,claim,observation,artifact,malformed)
                            return
                        harness_correction(boundary,claim,parent_context if s_profile else observation,artifact,correct,malformed)
                        # Both values are valid PRE observations. A valid
                        # grammar is insufficient after correction settlement.
                        tampered=correct.replace(b"observation: passed",b"observation: expected_red")
                        self.assertNotEqual(tampered,correct)
                        (root/artifact).write_bytes(tampered)
                        try:
                            before=(root/state_ref).read_bytes()
                            refused=stage_tool("close",expected=1)
                            self.assertIn("settled correction artifact identity",str(refused))
                            self.assertEqual((root/state_ref).read_bytes(),before)
                        finally:
                            (root/artifact).write_bytes(correct)
                    # Exercise unindexed positive tester settlement without a
                    # preliminary ordinary index CAS; failed returns stay indexed.
                    unindexed_protected=(closure_unindexed and protected_delivery and success
                                  and (stage=="IMPLEMENTATION" or closure_unindexed=="all"))
                    unindexed_plain=(closure_unindexed=="default" and not protected_delivery and success)
                    shortened_lane=unindexed_protected or unindexed_plain
                    unindexed_finalization=(full_matrix and (agent=="tester" or review) and success) or shortened_lane or publisher_s2 == "fresh"
                    if not protected_delivery and not unindexed_finalization:
                        persisted["metadata"]["raw_context"]["agent_outputs"].append(index_entry)
                    resolution_request = {"return": ret, "ordinary_evidence": ordinary, "acceptance": acceptance}
                    if observation:
                        resolution_request["context_observation"]=observation
                    if success and variant == "implementer.prepare":
                        persisted["artifacts"]["codebase_preparation_manifest"] = payload["result"]["codebase_preparation_manifest_ref"]
                    elif (success or lifecycle) and variant == "tester.pre":
                        persisted["artifacts"]["pre_test_report"] = payload["result"]["pre_test_report"]["report_ref"]
                        persisted["artifacts"]["base_spec_test_manifest"] = payload["result"]["pre_test_report"]["manifest_ref"]
                    elif (success or ((harness_post_retry or full_matrix or publisher_s2 == "review_failure") and stage=="TESTING")) and variant == "tester.verify":
                        persisted["artifacts"]["test_report"] = payload["result"]["test_report"]["report_ref"]
                    if agent == "tester" and success:
                        wrong_token = {**persisted, "execution": {**persisted["execution"],
                                       "dispatch_return": {"cycle_token": "superseded"}}}
                        # Missing native terminal must take precedence over the
                        # cycle-token check in the sealed owner-retirement lane.
                        # S verifies the pending tester cycle and the native terminal as separate authoritative
                        # refusals; no precedence between them is approved for S (see the PRE gap record).
                        expected_error=("Actual native terminal lifecycle is not established|pending tester cycle differs from allocated boundary"
                                        if owner_recovery=="sealed" and stage=="TESTING"
                                        else "pending tester cycle differs from allocated boundary"
                                        if s_profile else "cycle token")
                        with self.assertRaisesRegex((CheckError, ValueError), expected_error):
                            resolve(root, wrong_token, resolution_request)
                    if review and event!="blocked":
                        report_ptr = save(prefix+"review-report.json", payload["result"])
                        persisted["artifacts"]["review_report"] = report_ptr["ref"]
                        resolution_request["review_report"] = report_ptr
                    if active_v6:
                        # Publish ordinary index and artifact changes under the live CAS.
                        original_bytes=(root/state_ref).read_bytes()
                        if stage=="PREPARE_CODEBASE":
                            invalid=copy.deepcopy(persisted)
                            invalid["artifacts"]["test_report"]=prefix+"foreign-stage-output.json"
                            with self.assertRaisesRegex(CheckError,"cannot change artifact slot"):
                                publish_transition(root,state_ref,sha256(original_bytes),
                                    {"candidate":save(prefix+"wrong-stage-artifact.json",invalid)},update=True)
                            self.assertEqual((root/state_ref).read_bytes(),original_bytes)
                        publish_transition(root,state_ref,sha256(original_bytes),{"candidate":save(prefix+"ordinary-update.json",persisted)},update=True)
                        persisted=json.loads((root/state_ref).read_text(encoding="utf-8"))
                    if open_capture is not None and agent == "tester":
                        open_capture("pre_close", stage, root)
                    before = save(state_ref, persisted)
                    if lifecycle and agent=="tester":
                        if success:
                            report_path=root/payload["result"]["pre_test_report" if variant=="tester.pre" else "test_report"]["report_ref"]
                            raw_report=report_path.read_bytes()
                            if tester_facade:
                                # The actual close publisher must retain the
                                # exact claim/boundary and never mark absent
                                # or stale report evidence as delivered.
                                original_knowledge=copy.deepcopy(persisted["execution"]["project_knowledge"])
                                original_outputs=copy.deepcopy(persisted["metadata"]["raw_context"]["agent_outputs"])
                                for missing in (True,False):
                                    try:
                                        if missing:
                                            report_path.unlink()
                                        else:
                                            report_path.write_bytes(raw_report.replace(token.encode(),b"superseded-fixture-token"))
                                        waiting=stage_tool("close",expected=3)
                                        self.assertFalse(waiting["delivered"],waiting)
                                        self.assertEqual(waiting["delivery_diagnostic"]["code"],
                                            "missing_canonical_report" if missing else "canonical_report_cycle_mismatch")
                                        self.assertEqual(waiting["delivery_diagnostic"]["expected_cycle_token"],token)
                                        self.assertFalse(waiting["delivery_diagnostic"]["retry_safe"])
                                        self.assertFalse(waiting["delivery_diagnostic"]["transition_authorized"])
                                        self.assertTrue(waiting["delivery_diagnostic"]["expected_constraint"])
                                        persisted=json.loads((root/state_ref).read_bytes())
                                        self.assertEqual(persisted["execution"]["project_knowledge"],original_knowledge)
                                        self.assertEqual(persisted["metadata"]["raw_context"]["agent_outputs"],original_outputs)
                                        self.assertNotIn("delivered_report",persisted["execution"]["dispatch_return"])
                                    finally:
                                        report_path.write_bytes(raw_report)
                                before=save(state_ref,persisted)
                                # A current token in the other phase's report
                                # is not delivery of the canonical phase slot.
                                other=root/(folder+("test-report.json" if variant=="tester.pre" else "pre-test-report.md"))
                                prior_other=other.read_bytes() if other.exists() else None
                                try:
                                    report_path.unlink()
                                    other.write_bytes(canonical_bytes({"cycle_token":token}) if variant=="tester.pre"
                                        else ("\x60\x60\x60yaml\npre_test_report:\n  cycle_token: "+token+"\n\x60\x60\x60\n").encode())
                                    refused=stage_tool("close",expected=1)
                                    self.assertFalse(refused["runtime_updated"],refused)
                                    self.assertFalse(refused["delivered"],refused)
                                    self.assertEqual(refused["delivery_diagnostic"]["code"],"canonical_report_phase_mismatch")
                                    self.assertEqual((root/state_ref).read_bytes(),canonical_bytes(persisted))
                                finally:
                                    report_path.write_bytes(raw_report)
                                    if prior_other is None:
                                        other.unlink(missing_ok=True)
                                    else:
                                        other.write_bytes(prior_other)
                                if variant=="tester.pre":
                                    manifest_path=root/manifest["ref"]
                                    original_manifest_bytes=manifest_path.read_bytes()
                                    try:
                                        manifest_path.unlink()
                                        refused=stage_tool("close",expected=1)
                                        self.assertFalse(refused["runtime_updated"],refused)
                                        self.assertEqual(refused["delivery_diagnostic"]["code"],"missing_pre_manifest")
                                        self.assertFalse(refused["delivery_diagnostic"]["retry_safe"])
                                        self.assertFalse(refused["validation_diagnostic"]["transition_authorized"])
                                        self.assertEqual((root/state_ref).read_bytes(),canonical_bytes(persisted))
                                    finally:
                                        manifest_path.write_bytes(original_manifest_bytes)
                                    try:
                                        report_path.write_bytes(raw_report.replace(manifest["ref"].encode(),
                                            (folder+"foreign-manifest.json").encode()))
                                        refused=stage_tool("close",expected=1)
                                        self.assertFalse(refused["runtime_updated"],refused)
                                        self.assertEqual(refused["delivery_diagnostic"]["code"],"pre_manifest_ref_mismatch")
                                        self.assertEqual((root/state_ref).read_bytes(),canonical_bytes(persisted))
                                    finally:
                                        report_path.write_bytes(raw_report)
                                    # A required but omitted/null manifest reference
                                    # is distinct from a non-null foreign alias.
                                    for absent in (b"", b"  manifest_ref: null\n"):
                                        try:
                                            report_path.write_bytes(raw_report.replace(
                                                ("  manifest_ref: "+manifest["ref"]+"\n").encode(),absent))
                                            refused=stage_tool("close",expected=1)
                                            self.assertFalse(refused["runtime_updated"],refused)
                                            self.assertFalse(refused["delivered"],refused)
                                            self.assertEqual(refused["delivery_diagnostic"]["code"],"missing_pre_manifest_ref")
                                            self.assertEqual(refused["delivery_diagnostic"]["expected_manifest_ref"],manifest["ref"])
                                            self.assertEqual((root/state_ref).read_bytes(),canonical_bytes(persisted))
                                        finally:
                                            report_path.write_bytes(raw_report)
                                else:
                                    # Missing POST output evidence is a refusal,
                                    # not proof of successful case execution.
                                    case_path=root/post_case_evidence["ref"]
                                    case_bytes=case_path.read_bytes()
                                    try:
                                        case_path.unlink()
                                        refused=stage_tool("close",expected=1)
                                        self.assertFalse(refused["runtime_updated"],refused)
                                        self.assertFalse(refused["delivered"],refused)
                                        self.assertEqual((root/state_ref).read_bytes(),canonical_bytes(persisted))
                                    finally:
                                        case_path.write_bytes(case_bytes)
                            if variant=="tester.pre":
                                invalid=raw_report.replace(b"blockers: []",b"blockers:\n    - classification: unknown\n      detail: fixture blocker")
                            else:
                                bad=json.loads(raw_report)
                                bad["failures"]=[{"case_id":"VP-001","classification":"production_code","probable_cause":"fixture failure"}]
                                invalid=json.dumps(bad).encode()
                            report_path.write_bytes(invalid)
                            try:
                                failed_close=stage_tool("close",expected=1)
                                self.assertFalse(failed_close["runtime_updated"])
                                self.assertEqual(sha256((root/state_ref).read_bytes()),before["sha256"])
                            finally:
                                report_path.write_bytes(raw_report)
                            if variant=="tester.pre" and incident_close:
                                # Own subTest: a red diagnostic must not abort the rest of the lifecycle.
                                with self.subTest(obligation="PRE-O-014 incident close"):
                                    CandidateIntegrationTests.close_refuses_incident_fixture(self,root,state_ref,folder,report_path,raw_report,stage_tool)
                        if tester_facade and success:
                            # Use the real close implementation and state
                            # publication, injecting faults only at its CAS.
                            import tester_stage as close_impl
                            import io as close_io
                            from contextlib import redirect_stdout as close_stdout
                            def actual_close():
                                buffer=close_io.StringIO()
                                with close_stdout(buffer):
                                    code=close_impl.main(["close","--root",str(root),"--workflow-id",workflow,
                                        *(() if active_v6 else ("--candidate-v6",))])
                                return code,json.loads(buffer.getvalue())
                            original_state_bytes=(root/state_ref).read_bytes()
                            original_commit=close_impl.commit_candidate
                            fault_path=root/(manifest["ref"] if variant=="tester.pre" else post_case_evidence["ref"])
                            fault_bytes=fault_path.read_bytes()
                            def drift_before_seal(*args,**kwargs):
                                fault_path.write_bytes(fault_bytes+b" ")
                                return original_commit(*args,**kwargs)
                            try:
                                with patch.object(close_impl,"commit_candidate",side_effect=drift_before_seal):
                                    code,refused=actual_close()
                                self.assertEqual(code,1,refused)
                                self.assertFalse(refused["runtime_updated"])
                                self.assertFalse(refused["delivered"],refused)
                                self.assertEqual(refused["stage_return"]["verdict"],"delivered")
                                self.assertEqual((root/state_ref).read_bytes(),original_state_bytes)
                            finally:
                                fault_path.write_bytes(fault_bytes)
                            with patch.object(close_impl,"replace_locked",side_effect=OSError("tester close pre-CAS fault")):
                                code,refused=actual_close()
                            self.assertEqual(code,1,refused)
                            self.assertFalse(refused["runtime_updated"],refused)
                            self.assertFalse(refused["delivered"],refused)
                            self.assertEqual((root/state_ref).read_bytes(),original_state_bytes)
                            original_replace=close_impl.replace_locked
                            def lost_ack(*args,**kwargs):
                                original_replace(*args,**kwargs)
                                raise OSError("tester close post-CAS acknowledgement fault")
                            with patch.object(close_impl,"replace_locked",side_effect=lost_ack):
                                code,refused=actual_close()
                            self.assertEqual(code,1,refused)
                            # No acknowledgement in the response, but actual
                            # persisted state is authoritative after lost ack.
                            self.assertFalse(refused["runtime_updated"],refused)
                            self.assertFalse(refused["delivered"],refused)
                            self.assertEqual(refused["stage_return"]["verdict"],"delivered")
                            committed_close=json.loads((root/state_ref).read_bytes())
                            self.assertEqual(committed_close["execution"]["project_knowledge"],original_knowledge)
                            self.assertEqual(committed_close["execution"]["dispatch_return"]["last_verdict"],"delivered")
                            close_pin=copy.deepcopy(committed_close["execution"]["dispatch_return"])
                            returned_at=committed_close["execution"]["stage_clock"]["returned_at"]
                        closed_stage=stage_tool("close")
                        self.assertTrue(closed_stage["delivered"])
                        persisted=json.loads((root/state_ref).read_text(encoding="utf-8"))
                        if tester_facade:
                            delivery=persisted["execution"]["dispatch_return"]
                            if protected_delivery:
                                self.assertIn("delivery_revision",delivery)
                                self.assertNotIn("delivery_dependencies",delivery)
                            else:
                                self.assertNotIn("delivery_revision",delivery)
                                self.assertIn("delivery_dependencies",delivery)
                                self.assertEqual(delivery["delivery_dependencies"]["plan"],delivery["plan"])
                            if success:
                                self.assertEqual(delivery["delivered_report"],close_pin["delivered_report"])
                                for key in ("delivery_dependencies","delivery_revision"):
                                    self.assertEqual(delivery.get(key),close_pin.get(key))
                                self.assertEqual(persisted["execution"]["stage_clock"]["returned_at"],returned_at)
                        if legacy_tester_seal:
                            # Simulate a persisted pre-upgrade close in the
                            # isolated fixture, not a live API that drops pins.
                            self.assertFalse(protected_delivery)
                            delivery=persisted["execution"]["dispatch_return"]
                            self.assertIn("delivery_dependencies",delivery)
                            delivery.pop("delivery_dependencies")
                            saved_report=copy.deepcopy(delivery["delivered_report"])
                            saved_returned=persisted["execution"]["stage_clock"]["returned_at"]
                            save(state_ref,persisted)
                            repeated=stage_tool("close")
                            self.assertTrue(repeated["delivered"],repeated)
                            persisted=json.loads((root/state_ref).read_bytes())
                            self.assertNotIn("delivery_dependencies",persisted["execution"]["dispatch_return"])
                            self.assertEqual(persisted["execution"]["dispatch_return"]["delivered_report"],saved_report)
                            self.assertEqual(persisted["execution"]["stage_clock"]["returned_at"],saved_returned)
                        if harness_lifecycle:
                            # VP-026: real close telemetry must append exactly one
                            # record per transport token without affecting the seal.
                            self.assertTrue(closed_stage["telemetry"]["written"],closed_stage)
                            metrics=root/closed_stage["telemetry"]["path"]
                            metrics_bytes=metrics.read_bytes()
                            records=[json.loads(line) for line in metrics_bytes.splitlines()]
                            selected=[row for row in records if row["cycle_token"]==token]
                            self.assertEqual(len(selected),1)
                            self.assertEqual(selected[0]["phase"],stage)
                            self.assertEqual(selected[0]["outcome"],"delivered")
                            returned=persisted["execution"]["stage_clock"]["returned_at"]
                            seal=copy.deepcopy(persisted["execution"]["dispatch_return"]["delivered_report"])
                            repeated=stage_tool("close")
                            self.assertTrue(repeated["delivered"])
                            self.assertFalse(repeated["telemetry"]["written"])
                            self.assertEqual(metrics.read_bytes(),metrics_bytes)
                            persisted=json.loads((root/state_ref).read_bytes())
                            self.assertEqual(persisted["execution"]["stage_clock"]["returned_at"],returned)
                            self.assertEqual(persisted["execution"]["dispatch_return"]["delivered_report"],seal)
                            before_summary=(root/state_ref).read_bytes()
                            summary=stage_tool("summary")
                            self.assertEqual(summary["records"],len(records))
                            self.assertEqual(summary["invalid_lines"],0)
                            self.assertEqual((root/state_ref).read_bytes(),before_summary)
                        sealed=persisted["execution"]["dispatch_return"]["delivered_report"]
                        self.assertEqual(sealed["sha256"],sha256((root/sealed["ref"]).read_bytes()))
                        self.assertEqual((root/(folder+"core-artifact-"+sealed["sha256"]+".bin")).read_bytes(),(root/sealed["ref"]).read_bytes())
                        before=save(state_ref,persisted)
                    if protected_delivery and stage=="TESTING" and (sealed_recovery or owner_recovery=="sealed"):
                        block=persisted["execution"]["dispatch_return"]
                        revision=block["delivery_revision"]
                        from knowledge_delivery_revision import chain
                        original=chain(root,workflow,boundary,revision)[-1][1]
                        original_report=(root/original["snapshot"]["ref"]).read_bytes()
                        # No ordinary return has been delivered in this fixture.
                        for absent in (ret,ordinary,acceptance):
                            (root/absent["ref"]).unlink()
                        with self.assertRaisesRegex(CheckError,"contradicts no-start"):
                            no_start(root,persisted,{})
                        if owner_recovery=="sealed":
                            from knowledge_owner_recovery import observe
                            observation=observe(root,persisted,{"new_owner":"e"*64})
                            self.assertEqual(observation["native_lifecycle"]["status"],"started")
                            with self.assertRaisesRegex(CheckError,"observed native terminal"):
                                interrupted(root,persisted,{})
                            external=save(prefix+"cessation.json",{"fixture":"independent cessation"})
                            statement={**observation,"reason":"fixture owner retired before ordinary result",
                                "cessation_evidence":[external],"all_execution_stopped":True,"restart_prevented":True}
                            import base64
                            encoded=base64.b64encode(canonical_bytes(statement)).decode("ascii")
                            proc=subprocess.run(["node","-e",
                                "const c=require('node:crypto'),fs=require('node:fs');const v=JSON.parse(fs.readFileSync(0,'utf8'));const key=c.createPrivateKey({key:Buffer.from(v.key,'base64'),format:'der',type:'pkcs8'});process.stdout.write(c.sign(null,Buffer.from(v.statement,'base64'),key).toString('base64'));"],
                                input=json.dumps({"key":keys["priv"],"statement":encoded}),capture_output=True,text=True,check=True)
                            proof=save(prefix+"sealed-retirement.json",{"statement":encoded,"signature":proc.stdout})
                            with patch("knowledge_owner_recovery.cleanup",side_effect=OSError("fixture crash")):
                                # Post-CAS cleanup crash is committed and reported as cleanup_pending (baseline publish contract).
                                crashed=publish_update(root,state_ref,before["sha256"],"recover-owner",{"retirement":proof})
                            self.assertEqual(crashed["outcome"],"owner_recovered")
                            self.assertTrue(crashed["cleanup_pending"])
                            self.assertEqual(crashed["publication_status"],"committed")
                            persisted=json.loads((root/state_ref).read_text(encoding="utf-8"))
                            resolution=persisted["execution"]["project_knowledge"]["boundary_history"][-1]
                            before=save(state_ref,persisted)
                            for _ in range(2):
                                self.assertEqual(publish_update(root,state_ref,before["sha256"],"recover-owner-cleanup",
                                    {"retirement":proof})["outcome"],"owner_recovery_cleanup")
                            self.assertEqual(current_binding(root,workflow)["session_sha256"],"e"*64)
                        else:
                            with self.assertRaisesRegex(CheckError,"explicit ordinary return unavailability"):
                                interrupted(root,persisted,{})
                            recovery={"return_unavailable_reason":"fixture sealed report but ordinary result unavailable"}
                            terminal_path=root/lifecycle_ref(workflow,active,"terminal")
                            terminal_bytes=terminal_path.read_bytes()
                            terminal_path.unlink()
                            try:
                                with self.assertRaises(CheckError):
                                    interrupted(root,persisted,recovery)
                            finally:
                                terminal_path.write_bytes(terminal_bytes)
                            original_test=(root/verification).read_bytes()
                            try:
                                (root/verification).write_bytes(original_test+b"\nfixture delta")
                                with self.assertRaisesRegex(CheckError,"unresolved workspace delta"):
                                    interrupted(root,persisted,recovery)
                            finally:
                                (root/verification).write_bytes(original_test)
                            recovery["diagnostic"]=save(prefix+"sealed-interrupted.json",interrupted(root,persisted,recovery)["diagnostic"])
                            resolution=save(prefix+"sealed-resolution.json",interrupted(root,persisted,recovery)["resolution"])
                            recovery["resolution"]=resolution
                            publish_update(root,state_ref,before["sha256"],"interrupted",recovery)
                            persisted=json.loads((root/state_ref).read_text(encoding="utf-8"))
                            before=save(state_ref,persisted)
                            self.assertEqual(publish_update(root,state_ref,before["sha256"],"recover-lease",{"boundary":active})["outcome"],"lease_already_released")
                        self.assertEqual(sha256((root/state_ref).read_bytes()),before["sha256"])
                        value=json.loads((root/resolution["ref"]).read_text(encoding="utf-8"))
                        self.assertEqual(value["return_disposition"],"not_delivered")
                        self.assertEqual(value["delivery_revision"],revision)
                        self.assertIsNone(value["return"])
                        self.assertEqual((root/original["snapshot"]["ref"]).read_bytes(),original_report)
                        ordinary_state=copy.deepcopy(persisted)
                        ordinary_state["execution"]["blocker"]={"resume_target":stage,"reason":"sealed delivery recovery fixture"}
                        ordinary_update(ordinary_state,"sealed-recovery-blocker")
                        advance("testing_blocked","BLOCKED",recovery_resolution=resolution)
                        advance("cancelled","CANCELLED")
                        self.assertEqual(historical(root,persisted)["resolution_count"],3)
                        return
                    if protected_delivery and stage=="TESTING" and reject_artifact=="projection":
                        from knowledge_return_rejection import proposal as reject_proposal
                        wrong=copy.deepcopy(payload)
                        wrong["result"]["test_report"]["report_ref"]=prefix+"wrong-report.json"
                        wrong_raw=save(prefix+"wrong-projection.json",wrong)
                        code,checker,_=build_report(argparse.Namespace(dispatch=dispatch_ref["ref"],result=wrong_raw["ref"],boundary_evidence=ordinary["ref"]),root)
                        self.assertEqual(code,0,checker)
                        wrong_checker=save(prefix+"wrong-projection-checker.json",checker)
                        with self.assertRaises(CheckError):
                            publish_update(root,state_ref,before["sha256"],"index-result",{"return":wrong_raw,"ordinary_evidence":ordinary,"acceptance":wrong_checker})
                        rejection={"raw_return":wrong_raw,"ordinary_evidence":ordinary,"checker":wrong_checker,
                                   "correction_unavailable_reason":"fixture return references wrong report"}
                        diagnostic=reject_proposal(root,persisted,rejection)["diagnostic"]
                        self.assertEqual(diagnostic["code"],"tester_return_projection_mismatch")
                        self.assertEqual(diagnostic["projection_mismatches"][0]["field"],"report_ref")
                        rejection["diagnostic"]=save(prefix+"wrong-projection-diagnostic.json",diagnostic)
                        rejection["resolution"]=save(prefix+"wrong-projection-resolution.json",reject_proposal(root,persisted,rejection)["resolution"])
                        publish_update(root,state_ref,before["sha256"],"reject-return",rejection)
                        persisted=json.loads((root/state_ref).read_text(encoding="utf-8"))
                        ordinary_state=copy.deepcopy(persisted)
                        ordinary_state["execution"]["blocker"]={"resume_target":stage,"reason":"fixture return projection mismatch"}
                        ordinary_update(ordinary_state,"wrong-projection-blocker")
                        advance("testing_blocked","BLOCKED",recovery_resolution=rejection["resolution"])
                        advance("cancelled","CANCELLED")
                        self.assertEqual(historical(root,persisted)["resolution_count"],3)
                        return
                    if protected_delivery and not unindexed_protected:
                        invalid=copy.deepcopy(persisted)
                        invalid["metadata"]["raw_context"]["agent_outputs"].append(index_entry)
                        with self.assertRaisesRegex(CheckError,"protected core result index"):
                            publish_transition(root,state_ref,before["sha256"],{"candidate":save(prefix+"forged-index.json",invalid)},update=True)
                        # Ordinary nested/direct worker records remain outside the core index.
                        noncore=copy.deepcopy(persisted)
                        worker={**index_entry,"dispatch_id":"worker-"+did,"agent":"worker","variant":"implementer.change"}
                        noncore["metadata"]["raw_context"]["agent_outputs"].append(worker)
                        publish_transition(root,state_ref,before["sha256"],{"candidate":save(prefix+"worker-index.json",noncore)},update=True)
                        persisted=json.loads((root/state_ref).read_text(encoding="utf-8"))
                        before=save(state_ref,persisted)
                        noncore=copy.deepcopy(persisted)
                        noncore["metadata"]["raw_context"]["agent_outputs"].remove(worker)
                        publish_transition(root,state_ref,before["sha256"],{"candidate":save(prefix+"remove-worker-index.json",noncore)},update=True)
                        persisted=json.loads((root/state_ref).read_text(encoding="utf-8"))
                        before=save(state_ref,persisted)
                        indexed=publish_update(root,state_ref,before["sha256"],"index-result",resolution_request)
                        self.assertEqual(indexed["outcome"],"result_indexed")
                        persisted=json.loads((root/state_ref).read_text(encoding="utf-8"))
                        before=save(state_ref,persisted)
                        self.assertEqual(publish_update(root,state_ref,before["sha256"],"index-result",resolution_request)["outcome"],"result_already_indexed")
                        self.assertEqual(sha256((root/state_ref).read_bytes()),before["sha256"])
                        persisted=json.loads((root/state_ref).read_text(encoding="utf-8"))
                        before=save(state_ref,persisted)
                        if review and reject_artifact=="review":
                            from knowledge_return_rejection import proposal as reject_proposal
                            rejection={"raw_return":ret,"ordinary_evidence":ordinary,"checker":acceptance,
                                       "candidate":indexed["candidate"],"correction_unavailable_reason":"fixture review report mismatch"}
                            with self.assertRaisesRegex(CheckError,"No deterministic review artifact mismatch"):
                                reject_proposal(root,persisted,rejection)
                            (root/report_ptr["ref"]).write_bytes(canonical_bytes({"review_findings":[]}))
                            diagnostic=reject_proposal(root,persisted,rejection)["diagnostic"]
                            self.assertEqual(diagnostic["code"],"review_report_projection_mismatch")
                            self.assertEqual(diagnostic["rejected_candidate"],indexed["candidate"])
                            rejection["diagnostic"]=save(prefix+"review-artifact-diagnostic.json",diagnostic)
                            rejection["resolution"]=save(prefix+"review-artifact-resolution.json",reject_proposal(root,persisted,rejection)["resolution"])
                            old_cycle=persisted["execution"]["review_cycle"]
                            publish_update(root,state_ref,before["sha256"],"reject-return",rejection)
                            persisted=json.loads((root/state_ref).read_text(encoding="utf-8"))
                            self.assertEqual(persisted["execution"]["review_cycle"],old_cycle)
                            ordinary_state=copy.deepcopy(persisted)
                            ordinary_state["execution"]["blocker"]={"resume_target":stage,"reason":"fixture reviewer artifact mismatch"}
                            ordinary_update(ordinary_state,"review-artifact-blocker")
                            advance("blocked","BLOCKED",recovery_resolution=rejection["resolution"])
                            advance("cancelled","CANCELLED")
                            self.assertEqual(historical(root,persisted)["resolution_count"],4)
                            return
                        if stage=="TESTING" and reject_artifact in (True,"dependency"):
                            from knowledge_return_rejection import proposal as reject_proposal
                            block=persisted["execution"]["dispatch_return"]
                            original=block["delivery_revision"]
                            report_path=root/block["delivered_report"]["ref"]
                            original_raw=report_path.read_bytes()
                            req_reject={"raw_return":ret,"ordinary_evidence":ordinary,"checker":acceptance,
                                "candidate":indexed["candidate"],"correction_unavailable_reason":"fixture sealed artifact mismatch"}
                            with self.assertRaisesRegex(CheckError,"No deterministic sealed artifact mismatch"):
                                reject_proposal(root,persisted,req_reject)
                            report_path.write_bytes(original_raw+b" ")
                            with self.assertRaisesRegex(CheckError,"Mechanical correction remains available"):
                                reject_proposal(root,persisted,req_reject)
                            report_path.write_bytes(original_raw)
                            stale_proposal=resolve(root,persisted,resolution_request)
                            stale_request={**resolution_request,"receipt":save(prefix+"reject-race-receipt.json",stale_proposal["receipt"])}
                            stale_request["resolution"]=save(prefix+"reject-race-resolution.json",{**stale_proposal["resolution"],"receipt":stale_request["receipt"]})
                            stale_sha=before["sha256"]
                            if reject_artifact=="dependency":
                                dependency_path=root/persisted["artifacts"]["test_execution_plan"]
                                dependency_path.write_bytes(dependency_path.read_bytes()+b" ")
                            else:
                                altered=json.loads(original_raw)
                                altered["status"]="failed"
                                report_path.write_bytes(canonical_bytes(altered))
                            with self.assertRaisesRegex(CheckError,"exact current provisional candidate"):
                                reject_proposal(root,persisted,{key:value for key,value in req_reject.items() if key!="candidate"})
                            diagnostic=reject_proposal(root,persisted,req_reject)["diagnostic"]
                            self.assertEqual(diagnostic["category"],"artifact_mismatch")
                            self.assertEqual(diagnostic["rejected_candidate"],indexed["candidate"])
                            self.assertTrue(diagnostic["artifact_mismatches"])
                            req_reject["diagnostic"]=save(prefix+"artifact-rejection.json",diagnostic)
                            req_reject["resolution"]=save(prefix+"artifact-resolution.json",reject_proposal(root,persisted,req_reject)["resolution"])
                            result=publish_update(root,state_ref,stale_sha,"reject-return",req_reject)
                            self.assertEqual(result["outcome"],"return_rejected")
                            persisted=json.loads((root/state_ref).read_text(encoding="utf-8"))
                            self.assertFalse(any(isinstance(e,dict) and e.get("dispatch_id")==did for e in persisted["metadata"]["raw_context"]["agent_outputs"]))
                            winner_sha=sha256((root/state_ref).read_bytes())
                            with self.assertRaises((CheckError,OSError)):
                                publish_update(root,state_ref,stale_sha,"commit",stale_request)
                            with self.assertRaises(CheckError):
                                reject_proposal(root,persisted,req_reject)
                            self.assertEqual(sha256((root/state_ref).read_bytes()),winner_sha)
                            # Retained rejection evidence, not mutable original aliases, is historical authority.
                            (root/ret["ref"]).write_bytes(b"overwritten ordinary alias")
                            ordinary_state=copy.deepcopy(persisted)
                            ordinary_state["execution"]["blocker"]={"resume_target":stage,"reason":"fixture artifact rejection"}
                            ordinary_update(ordinary_state,"artifact-rejection-blocker")
                            advance("testing_blocked","BLOCKED",recovery_resolution=req_reject["resolution"])
                            advance("cancelled","CANCELLED")
                            self.assertEqual(historical(root,persisted)["resolution_count"],3)
                            return
                        if stage=="TESTING" and s_profile and open_capture is not None and not s_deferral and s_correct!="CODE_REVIEW":
                            # Sealed claimed S tester (real seal, native terminal and index-free delivery).
                            open_capture("sealed", stage, root)
                            return
                        for replacement in ([],[{"result_contract":"result-contract/v1",**index_entry,"result_ref":"forged"}]):
                            invalid=copy.deepcopy(persisted)
                            invalid["metadata"]["raw_context"]["agent_outputs"]=replacement
                            with self.assertRaisesRegex(CheckError,"protected core result index"):
                                publish_transition(root,state_ref,before["sha256"],{"candidate":save(prefix+"mutated-index.json",invalid)},update=True)
                    if lifecycle and review and event!="blocked":
                        bad=save(prefix+"wrong-review-report.json",{"review_findings":[]})
                        wrong=copy.deepcopy(persisted)
                        if unindexed_finalization:
                            # Isolate the report-projection guard on a private
                            # comparison state; never publish this index.
                            if unindexed_protected:
                                from knowledge_result_lineage import ingest
                                wrong["metadata"]["raw_context"]["agent_outputs"]=ingest(root,persisted,resolution_request)["agent_outputs"]
                            else:
                                wrong["metadata"]["raw_context"]["agent_outputs"].append(index_entry)
                        review_comparison=copy.deepcopy(wrong)
                        wrong["artifacts"]["review_report"]=bad["ref"]
                        expected_error=("Reviewer report slot changed after provisional indexing"
                                        if protected_delivery else "differs from actual structured return")
                        with self.assertRaisesRegex(CheckError,expected_error):
                            resolve(root,wrong,{**resolution_request,"review_report":bad},review=True)
                        if protected_delivery:
                            # The original slot must still independently reject
                            # changed report bytes, not just a substituted path.
                            original_path=root/report_ptr["ref"]
                            original_raw=original_path.read_bytes()
                            try:
                                original_path.write_bytes((root/bad["ref"]).read_bytes())
                                bad_same_slot={"ref":report_ptr["ref"],"sha256":sha256(original_path.read_bytes())}
                                with self.assertRaisesRegex(CheckError,"differs from actual structured return"):
                                    resolve(root,review_comparison,{**resolution_request,"review_report":bad_same_slot},review=True)
                            finally:
                                original_path.write_bytes(original_raw)
                    if foreign_scope and stage=="IMPLEMENTATION":
                        foreign=root/"src/foreign.py"
                        foreign.parent.mkdir(parents=True,exist_ok=True)
                        foreign.write_bytes(b"foreign\n")
                        original=(root/state_ref).read_bytes()
                        try:
                            resolve(root,persisted,resolution_request,review=review)
                        except CheckError as error:
                            self.assertEqual(foreign.read_bytes(),b"foreign\n")
                            return str(error),original,(root/state_ref).read_bytes()
                        self.fail("settlement accepted a foreign out-of-scope change")
                    # Resolve a provisional copy solely for fixture comparison.
                    # Actual finalization must create its own checker/index.
                    comparison_state=persisted
                    if unindexed_finalization:
                        comparison_state=copy.deepcopy(persisted)
                        if unindexed_protected:
                            from knowledge_result_lineage import ingest as closure_ingest
                            projection=closure_ingest(root,persisted,resolution_request)
                            comparison_state["metadata"]["raw_context"]["agent_outputs"]=projection["agent_outputs"]
                        else:
                            comparison_state["metadata"]["raw_context"]["agent_outputs"].append(index_entry)
                    resolved = resolve(root, comparison_state, resolution_request, review=review)
                    if protected_delivery and agent=="tester" and persisted["execution"]["dispatch_return"].get("delivery_revision"):
                        from knowledge_delivery_revision import chain
                        revision=chain(root,workflow,boundary,persisted["execution"]["dispatch_return"]["delivery_revision"])[-1][1]
                        self.assertEqual(resolved["receipt"]["stage_dependencies"],revision["dependencies"])
                        self.assertEqual(resolved["resolution"]["delivery_revision"],persisted["execution"]["dispatch_return"]["delivery_revision"])
                    resolution = dict(resolved["resolution"])
                    if not review:
                        resolution_request["receipt"] = save(prefix+"receipt.json", resolved["receipt"])
                        resolution["receipt"] = resolution_request["receipt"]
                    resolution_request["resolution"] = save(prefix+"resolution.json", resolution)
                    old_cycle=persisted["execution"]["review_cycle"]
                    profile_finalization=(success and stage=="IMPLEMENTATION"
                                          and (protected_delivery or harness_lifecycle))
                    if publisher_s2 == "fresh" or (publisher_s2 in ("indexed", "failure") and stage == "IMPLEMENTATION") or shortened_lane or (full_matrix and (agent=="tester" or review)) or profile_finalization or (advisor_only and review) or (stop_indexed and stage=="IMPLEMENTATION"):
                        # W03e: tester close and review artifact validation remain
                        # independent of the single index/resolution CAS.
                        if shortened_lane:
                            # W05a.2b: the actual native return omits only identity.
                            # Keep the original complete fixture for comparison above.
                            identity_fields=("result_contract","variant","invocation_kind","dispatch_id",
                                             "agent","executor_agent","workflow_id","current_state",
                                             "bundle_sha256","prompt_sha256")
                            shortened={k:v for k,v in payload.items() if k not in identity_fields}
                            ret=save(ret["ref"],shortened)
                            legacy_code,legacy_report,_=build_report(argparse.Namespace(dispatch=dispatch_ref["ref"],
                                result=ret["ref"],boundary_evidence=ordinary["ref"],
                                context_observation=observation["ref"] if observation else None),root)
                            self.assertNotEqual(legacy_code,0)
                            state_before=(root/state_ref).read_bytes()
                            if unindexed_protected:
                                with self.assertRaises(CheckError):
                                    publish_update(root,state_ref,before["sha256"],"index-result",
                                                   {"return":ret,"ordinary_evidence":ordinary,"acceptance":acceptance})
                                self.assertEqual((root/state_ref).read_bytes(),state_before)
                                from knowledge_return_rejection import checked_rejection
                                legacy_ref=save(prefix+"strict-shortened-checker.json",legacy_report)
                                with self.assertRaisesRegex(CheckError,"valid normalized schema"):
                                    checked_rejection(root,workflow,boundary,ret,ordinary,legacy_ref,fresh_normalized=True)
                                self.assertEqual((root/state_ref).read_bytes(),state_before)
                            if stage=="PREPARE_CODEBASE" and closure_unindexed in ("all","default"):
                                # W05b: raw reference only, exact canonical compile
                                # facts from the approved manifest; no inline duplicate.
                                shortened["result"]={k:v for k,v in shortened["result"].items()
                                                     if k!="compile_validation"}
                                shortened["result"]["compile_validation_ref"]=compile
                                ret=save(ret["ref"],shortened)
                        final_request={"boundary":active,"return":ret,"ordinary_evidence":ordinary}
                        if not unindexed_finalization:
                            final_request["acceptance"]=acceptance
                        if review and "review_report" in resolution_request:
                            final_request["review_report"]=resolution_request["review_report"]
                        if "context_observation" in resolution_request:
                            final_request["context_observation"]=resolution_request["context_observation"]
                        original_state=(root/state_ref).read_bytes()
                        original_index=copy.deepcopy(persisted["metadata"]["raw_context"]["agent_outputs"])
                        # Before the first resolution the history key is absent;
                        # preparation may also precede any tester delivery.
                        original_history=copy.deepcopy(persisted["execution"]["project_knowledge"].get("boundary_history",[]))
                        original_delivery_present="dispatch_return" in persisted["execution"]
                        original_delivery=copy.deepcopy(persisted["execution"].get("dispatch_return"))
                        original_advisor=copy.deepcopy(persisted["execution"].get("advisor_reconciliation"))
                        if unindexed_finalization:
                            self.assertFalse(any(e.get("dispatch_id")==did for e in original_index))
                        if publisher_s2 in ("fresh", "indexed") and not review:
                            dependency = (manifest["ref"] if variant == "tester.pre" else
                                          post_case_evidence["ref"] if variant == "tester.verify" else
                                          report_ptr["ref"] if review else None)
                            self.publisher_s2_final_checks(root, state_ref, final_request, resolution_request,
                                payload, stage, active, claim, source, dependency)
                        if tester_facade and agent=="tester" and success:
                            # Semantically unchanged JSON is still a different
                            # dependency revision. Neither close retry nor
                            # core finalization may silently adopt it.
                            dependency_path=root/(manifest["ref"] if variant=="tester.pre" else post_case_evidence["ref"])
                            dependency_bytes=dependency_path.read_bytes()
                            try:
                                dependency_path.write_bytes(dependency_bytes+b" ")
                                refused=stage_tool("close",expected=1)
                                self.assertFalse(refused["runtime_updated"],refused)
                                self.assertEqual((root/state_ref).read_bytes(),original_state)
                                with self.assertRaisesRegex(CheckError,"dependenc|changed after seal"):
                                    publish_update(root,state_ref,before["sha256"],"finalize-return",final_request)
                                self.assertEqual((root/state_ref).read_bytes(),original_state)
                                from knowledge_finalization import journal_ref
                                self.assertFalse((root/journal_ref(workflow,active)).exists())
                            finally:
                                dependency_path.write_bytes(dependency_bytes)
                        if shortened_lane:
                            malformed=save(prefix+"closure-invalid-return.json",{})
                            with self.assertRaises(CheckError):
                                publish_update(root,state_ref,before["sha256"],"finalize-return",{**final_request,"return":malformed})
                            self.assertEqual((root/state_ref).read_bytes(),original_state)
                            bad_payloads=[{**shortened,"dispatch_id":"foreign-dispatch"},
                                          {k:v for k,v in shortened.items() if k!="result"},
                                          {k:v for k,v in shortened.items() if k!="context_preflight"},
                                          {k:v for k,v in shortened.items() if k!="proposed_event"}]
                            if "compile_validation" in shortened["result"]:
                                bad_payloads.append({**shortened,"result":{k:v for k,v in shortened["result"].items()
                                                                         if k!="compile_validation"}})
                            if "compile_validation_ref" in shortened["result"]:
                                bad_payloads.extend([
                                    {**shortened,"result":{k:v for k,v in shortened["result"].items() if k!="compile_validation_ref"}},
                                    {**shortened,"result":{**shortened["result"],"compile_validation":payload["result"]["compile_validation"]}},
                                    {**shortened,"result":{**shortened["result"],"compile_validation_ref":{**compile,"sha256":"0"*64}}}])
                            for bad_payload in bad_payloads:
                                invalid_return=save(prefix+"closure-invalid-normalized.json",bad_payload)
                                with self.assertRaises(CheckError):
                                    publish_update(root,state_ref,before["sha256"],"finalize-return",
                                                   {**final_request,"return":invalid_return})
                                self.assertEqual((root/state_ref).read_bytes(),original_state)
                        if shortened_lane and stage=="PREPARE_CODEBASE" and closure_unindexed in ("all","default"):
                            # RT-25: manifest repair must happen before journal
                            # preparation, under the same original claim and CAS.
                            manifest_path=root/manifest["ref"]
                            manifest_bytes=manifest_path.read_bytes()
                            original_manifest=json.loads(manifest_bytes)
                            surface=original_manifest["entries"][0]
                            bad_manifests=[
                                ({**original_manifest,"gaps":[{"surface_id":surface["surface_id"],"reason":"duplicate"}]},"duplicate surface_id"),
                                ({**original_manifest,"entries":[{**surface,"signature":"different signature"}]},"Prepared signature differs"),
                                ({**original_manifest,"entries":[]},"missing surface_id"),
                                ({**original_manifest,"entries":[{**surface,"surface_id":"foreign"}]},"unapproved target")]
                            for invalid_manifest,message in bad_manifests:
                                try:
                                    manifest_path.write_bytes(canonical_bytes(invalid_manifest))
                                    with self.assertRaisesRegex(CheckError,message):
                                        publish_update(root,state_ref,before["sha256"],"finalize-return",final_request)
                                    self.assertEqual((root/state_ref).read_bytes(),original_state)
                                finally:
                                    manifest_path.write_bytes(manifest_bytes)
                            compile_path=root/compile["ref"]
                            compile_bytes=compile_path.read_bytes()
                            try:
                                compile_path.write_bytes(canonical_bytes({**payload["result"]["compile_validation"],"commands":["another command"]}))
                                with self.assertRaisesRegex(CheckError,"compile_validation_ref differs"):
                                    publish_update(root,state_ref,before["sha256"],"finalize-return",final_request)
                                self.assertEqual((root/state_ref).read_bytes(),original_state)
                                # The full inline legacy transport must still
                                # enforce exact equality, never prefer stale facts.
                                inline=save(prefix+"legacy-inline-preparation.json",payload)
                                with self.assertRaisesRegex(CheckError,"differing fields commands"):
                                    publish_update(root,state_ref,before["sha256"],"finalize-return",{**final_request,"return":inline})
                                self.assertEqual((root/state_ref).read_bytes(),original_state)
                            finally:
                                compile_path.write_bytes(compile_bytes)
                            from knowledge_finalization import journal_ref
                            self.assertFalse((root/journal_ref(workflow,active)).exists())
                        with self.assertRaises(CheckError):
                            publish_update(root,state_ref,"0"*64,"finalize-return",final_request)
                        self.assertEqual((root/state_ref).read_bytes(),original_state)
                        if shortened_lane and stage=="IMPLEMENTATION":
                            from knowledge_finalization import journal_ref, CONTRACT_V2, CONTRACT_V4
                            with patch("knowledge_activation.replace_locked",side_effect=OSError("normalized return pre-CAS fault")):
                                with self.assertRaises(OSError):
                                    publish_update(root,state_ref,before["sha256"],"finalize-return",final_request)
                            self.assertEqual((root/state_ref).read_bytes(),original_state)
                            normalized_journal_path=root/journal_ref(workflow,active)
                            normalized_journal_bytes=normalized_journal_path.read_bytes()
                            self.assertEqual(json.loads(normalized_journal_bytes)["contract"],CONTRACT_V2 if protected_delivery else CONTRACT_V4)
                            self.assertEqual(recovery_status(root,persisted)["finalization"]["status"],"prepared")
                        if stop_indexed and stage=="IMPLEMENTATION":
                            from knowledge_finalization import journal_ref
                            from check_knowledge_targets import canonical_digest as indexed_stop_digest
                            self.assertTrue(active_v6 and not unindexed_finalization)
                            self.assertTrue(any(e.get("dispatch_id")==did for e in original_index))
                            with patch("knowledge_activation.replace_locked",side_effect=OSError("bound indexed pre-CAS fault")):
                                with self.assertRaises(OSError):
                                    publish_update(root,state_ref,before["sha256"],"finalize-return",final_request)
                            self.assertEqual((root/state_ref).read_bytes(),original_state)
                            journal_path=root/journal_ref(workflow,active)
                            journal_bytes=journal_path.read_bytes()
                            observed=recovery_status(root,persisted)
                            self.assertEqual(observed["finalization"]["status"],"prepared")
                            self.assertIsNotNone(observed["indexed_return_recovery"])
                            kstop=persisted["execution"]["project_knowledge"]
                            confirmation=save(prefix+"indexed-stop-confirmation.json",{
                                "contract":"knowledge-core-outstanding-stop-confirmation/v1",
                                "workflow_id":workflow,"decision":"cancel","from_state":stage,
                                "state_sha256":before["sha256"],
                                "history_digest":indexed_stop_digest(persisted["history"]),
                                "intent":kstop["intent"],"boundary":active,"claim":claim,
                                "native_owner":owner,"owner_epoch":boundary.get("owner_epoch"),
                                "user_message":"Explicit fixture stop with original indexed return"})
                            stopped=publish_update(root,state_ref,before["sha256"],"request-stop",
                                                   {"boundary":active,"confirmation":confirmation})
                            self.assertEqual(stopped["outcome"],"stop_fenced")
                            self.assertFalse(stopped["release_authorized"])
                            self.assertEqual((root/state_ref).read_bytes(),original_state)
                            self.assertEqual(journal_path.read_bytes(),journal_bytes)
                            self.assertEqual(recovery_status(root,persisted)["stop_fence"],stopped["stop_fence"])
                            with self.assertRaises(CheckError):
                                retained_binding(root,persisted,{})
                            self.assertEqual((root/state_ref).read_bytes(),original_state)
                        if stage=="PRE_IMPLEMENT_TESTING" and success:
                            with patch("knowledge_activation.replace_locked",side_effect=OSError("tester pre-CAS fault")):
                                with self.assertRaises(OSError):
                                    publish_update(root,state_ref,before["sha256"],"finalize-return",final_request)
                            self.assertEqual((root/state_ref).read_bytes(),original_state)
                            self.assertEqual(recovery_status(root,persisted)["finalization"]["status"],"prepared")
                            hold_request={"boundary":active,"reason":"fixture prepared publication interrupted"}
                            held=publish_update(root,state_ref,before["sha256"],"record-finalization-hold",hold_request)
                            self.assertFalse(held["release_authorized"])
                            self.assertEqual((root/state_ref).read_bytes(),original_state)
                            held_value=json.loads((root/held["audit"]["ref"]).read_bytes())
                            self.assertEqual(held_value["index_rows"],[] if unindexed_finalization else [index_entry])
                            self.assertEqual(held_value["prepared_finalization"]["status"],"prepared")
                            self.assertEqual(publish_update(root,state_ref,before["sha256"],"record-finalization-hold",hold_request),held)
                            for competing in ("commit","index-result","redeliver","record-partial","interrupted"):
                                with self.assertRaisesRegex(CheckError,"Prepared finalization blocks"):
                                    publish_update(root,state_ref,before["sha256"],competing,resolution_request)
                                self.assertEqual((root/state_ref).read_bytes(),original_state)
                        if stage=="TESTING" and success:
                            report_file=root/original_delivery["delivered_report"]["ref"]
                            original_report=report_file.read_bytes()
                            from knowledge_activation import _temporary as stage_finalization_bytes
                            def change_report_after_stage(parent,raw):
                                temp=stage_finalization_bytes(parent,raw)
                                report_file.write_bytes(original_report+b" ")
                                return temp
                            try:
                                with patch("knowledge_activation._temporary",side_effect=change_report_after_stage):
                                    with self.assertRaises(CheckError):
                                        publish_update(root,state_ref,before["sha256"],"finalize-return",final_request)
                            finally:
                                report_file.write_bytes(original_report)
                            self.assertEqual((root/state_ref).read_bytes(),original_state)
                        if review and event=="blocked":
                            hold_request={"boundary":active,"reason":"fixture indexed reviewer interrupted"}
                            held=publish_update(root,state_ref,before["sha256"],"record-indexed-hold",hold_request)
                            self.assertFalse(held["release_authorized"])
                            held_value=json.loads((root/held["audit"]["ref"]).read_bytes())
                            self.assertEqual(held_value["review_readiness"],boundary["readiness"])
                            self.assertEqual((root/state_ref).read_bytes(),original_state)
                        if review and event!="blocked":
                            without_report={k:v for k,v in final_request.items() if k!="review_report"}
                            with self.assertRaisesRegex(CheckError,"exact review report pointer"):
                                publish_update(root,state_ref,before["sha256"],"finalize-return",without_report)
                            self.assertEqual((root/state_ref).read_bytes(),original_state)
                            if publisher_s2 in ("fresh", "indexed"):
                                self.publisher_s2_final_checks(root, state_ref, final_request, resolution_request,
                                    payload, stage, active, claim, source, report_ptr["ref"])
                            # Simulate lost acknowledgment after atomic reviewer
                            # cycle/index/history replacement.
                            with patch("knowledge_activation._sync_dir",side_effect=OSError("review post-CAS fault")):
                                with self.assertRaises(OSError):
                                    publish_update(root,state_ref,before["sha256"],"finalize-return",final_request)
                            committed_bytes=(root/state_ref).read_bytes()
                            self.assertNotEqual(committed_bytes,original_state)
                            result=publish_update(root,state_ref,sha256(committed_bytes),"finalize-return",final_request)
                            self.assertEqual(result["outcome"],"already_committed")
                        else:
                            result=publish_update(root,state_ref,before["sha256"],"finalize-return",final_request)
                        after=(root/state_ref).read_bytes()
                        published=json.loads(after)
                        new_entry={**index_entry,"acceptance_ref":result["acceptance"]["ref"]}
                        if unindexed_protected:
                            new_entry["candidate"]=json.loads((root/result["journal"]["ref"]).read_bytes())["index_entry"]["candidate"]
                        expected_index=original_index+([new_entry] if unindexed_finalization else [])
                        self.assertEqual(published["metadata"]["raw_context"]["agent_outputs"],expected_index)
                        self.assertEqual("dispatch_return" in published["execution"],original_delivery_present)
                        self.assertEqual(published["execution"].get("dispatch_return"),original_delivery)
                        self.assertEqual(published["execution"].get("advisor_reconciliation"),original_advisor)
                        if review:
                            self.assertEqual(published["execution"]["review_cycle"],old_cycle+(1 if event!="blocked" else 0))
                            expected_review=copy.deepcopy(resolved["review"])
                            if expected_review is not None and shortened_lane:
                                # The comparison used the full envelope; the
                                # committed review must pin the actual raw bytes.
                                expected_review["return"]=final_request["return"]
                            self.assertEqual(published["execution"]["project_knowledge"]["review"],expected_review)
                        self.assertEqual(published["execution"]["project_knowledge"]["boundary_history"],
                                         original_history+[result["resolution"]])
                        if unindexed_finalization:
                            self.assertEqual(json.loads((root/result["acceptance"]["ref"]).read_bytes()),report)
                        else:
                            self.assertEqual(result["acceptance"],acceptance)
                        self.assertFalse(result["retry_safe"])
                        with patch("knowledge_activation.replace_locked",side_effect=AssertionError("finalization replay cannot replace state")):
                            replay=publish_update(root,state_ref,sha256(after),"finalize-return",final_request)
                        self.assertEqual(replay["outcome"],"already_committed")
                        self.assertEqual(replay["resolution"],result["resolution"])
                        self.assertEqual((root/state_ref).read_bytes(),after)
                        if publisher_s2 and stage == "IMPLEMENTATION":
                            self.assertIsNone(published["execution"]["project_knowledge"].get("dispatch_claim"))
                            self.assertIsNone(published["execution"]["project_knowledge"].get(
                                "expected_review" if review else "outstanding_boundary"))
                            self.assertEqual(len([row for row in published["metadata"]["raw_context"]["agent_outputs"]
                                                  if row.get("dispatch_id") == did]), 1)
                            for scenario in ("stale_preimage", "altered_committed_replay"):
                                with self.subTest(publisher_s2_replay=scenario, stage=stage):
                                    replay_request = final_request
                                    replay_digest = before["sha256"]
                                    if scenario == "altered_committed_replay":
                                        replay_digest = sha256(after)
                                        alias = save(prefix+"publisher-s2-replay-alias.json",payload)
                                        replay_request = {**final_request, "return": alias}
                                    with self.assertRaises(CheckError):
                                        publish_update(root,state_ref,replay_digest,"finalize-return",replay_request)
                                    self.assertEqual((root/state_ref).read_bytes(),after)
                        resolution_request.update(acceptance=result["acceptance"],receipt=result["receipt"],resolution=result["resolution"])
                        resolution_request["return"]=final_request["return"]
                        resolution=json.loads((root/result["resolution"]["ref"]).read_bytes())
                        if legacy_tester_seal and agent=="tester" and success:
                            receipt=json.loads((root/result["receipt"]["ref"]).read_bytes())
                            deps=receipt["stage_dependencies"]
                            self.assertNotIn("plan",deps)
                            self.assertNotIn("report_evidence",deps)
                            self.assertIn("manifest" if variant=="tester.pre" else "case_evidence",deps)
                        if tester_facade and agent=="tester" and success and variant=="tester.verify":
                            self.assertIn({"original":post_case_evidence,"snapshot":{
                                "ref":folder+"core-artifact-"+post_case_evidence["sha256"]+".bin",
                                "sha256":post_case_evidence["sha256"]}},resolution["artifact_snapshots"])
                        if profile_finalization:
                            journal=json.loads((root/result["journal"]["ref"]).read_bytes())
                            self.assertEqual(journal["contract_profile"],persisted["execution"]["project_knowledge"]["contract_profile"])
                            if protected_delivery:
                                self.assertEqual(journal["index_entry"]["candidate"],resolution["result_candidate"])
                            if harness_lifecycle:
                                self.assertEqual(journal["request"]["context_observation"],resolution["context_observation"])
                        journal=json.loads((root/result["journal"]["ref"]).read_bytes())
                        # W05a.2a: actual fresh protected finalization and
                        # replay retain deterministic metadata, not new facts.
                        from knowledge_finalization import CONTRACT, CONTRACT_V2, CONTRACT_V3, CONTRACT_V4, verify_committed
                        if (protected_delivery and unindexed_finalization) or unindexed_plain:
                            from check_result_contract import extract_payload
                            from knowledge_core import pointer as original_pointer
                            from knowledge_delivery_revision import snapshot_ref
                            raw_snapshot=snapshot_ref(workflow,resolution["return"]["sha256"])
                            if protected_delivery:
                                candidate_record=original_pointer(root,workflow,resolution["result_candidate"])
                                self.assertEqual(candidate_record["raw_snapshot"],raw_snapshot)
                            saved_raw=original_pointer(root,workflow,raw_snapshot,json=False)
                            raw_payload,raw_errors=extract_payload(saved_raw.decode("utf-8-sig"))
                            self.assertFalse(raw_errors)
                            ref_only=shortened_lane and stage=="PREPARE_CODEBASE" and closure_unindexed in ("all","default")
                            self.assertEqual(journal["contract"],CONTRACT_V4 if unindexed_plain else CONTRACT_V3 if ref_only else CONTRACT_V2)
                            if shortened_lane and stage=="IMPLEMENTATION":
                                self.assertEqual(normalized_journal_path.read_bytes(),normalized_journal_bytes)
                            expected_projection={
                                "contract":"knowledge-normalized-return/v3" if unindexed_plain else "knowledge-normalized-return/v2" if ref_only else "knowledge-normalized-return/v1",
                                "dispatch":boundary["dispatch"],
                                "claim":resolution["claim"],"raw_return":resolution["return"],
                                "raw_snapshot":raw_snapshot,
                                "envelope":{**(payload if shortened_lane else raw_payload),"executor_agent":dispatch["agent"]}}
                            if unindexed_plain:
                                expected_projection.update(ordinary_snapshot=snapshot_ref(workflow,resolution["diagnostic"]["sha256"]),
                                                           acceptance_snapshot=snapshot_ref(workflow,resolution["acceptance"]["sha256"]))
                            if ref_only:
                                expected_projection["compile_evidence"]={"original":compile,"snapshot":snapshot_ref(workflow,compile["sha256"])}
                            self.assertEqual(journal["normalized_return"],expected_projection)
                            if shortened_lane:
                                self.assertEqual(raw_payload,shortened)
                                self.assertNotIn("dispatch_id",raw_payload)
                                self.assertEqual(journal["normalized_return"]["envelope"]["dispatch_id"],did)
                            self.assertEqual((root/final_request["return"]["ref"]).read_bytes(),saved_raw)
                            self.assertEqual(verify_committed(root,workflow,boundary,resolution,historical=True),journal)
                            forged=copy.deepcopy(journal)
                            forged["normalized_return"]["envelope"]["dispatch_id"]="forged"
                            def forged_pointer(*args,**kwargs):
                                if args[2]==resolution["finalization_journal"]:
                                    return forged
                                return original_pointer(*args,**kwargs)
                            with patch("knowledge_core.pointer",side_effect=forged_pointer):
                                with self.assertRaisesRegex(CheckError,"differs from prepared finalization journal"):
                                    verify_committed(root,workflow,boundary,resolution,historical=True)
                            self.assertEqual((root/state_ref).read_bytes(),after)
                        else:
                            self.assertEqual(journal["contract"],CONTRACT)
                            self.assertNotIn("normalized_return",journal)
                    else:
                        result = publish_update(root, state_ref, before["sha256"],
                            "review-commit" if review else "commit", resolution_request)
                    self.assertIs(result["ordinary_success"], success and event not in ("findings_found","test_artifact_failure"))
                    self.assertFalse(result["transition_authorized"])
                    persisted = json.loads((root / state_ref).read_text(encoding="utf-8"))
                    self.assertEqual(persisted["current_state"], stage)
                    if ((publisher_s2 == "review" and stage == "PRE_IMPLEMENT_TESTING")
                            or (publisher_s2 == "review_failure" and stage == "TESTING")):
                        # Probe the real entry boundary: normal transition publication
                        # cannot produce CODE_REVIEW with either negative lineage.
                        # Do not forge a review-stage history to reach prepare's later fence.
                        from knowledge_core import latest, pointer, closed as settled_closed
                        from knowledge_result_lineage import committed_payload
                        from knowledge_transition import transition_edge
                        original_state = (root/state_ref).read_bytes()
                        knowledge = persisted["execution"]["project_knowledge"]
                        records = settled_closed(root, workflow, knowledge)
                        latest_boundary, latest_resolution = records[-1]
                        last, receipt = latest(root, workflow, knowledge)
                        self.assertEqual(latest_boundary["state"], stage)
                        self.assertEqual(last, latest_resolution["receipt"])
                        self.assertEqual(receipt, pointer(root, workflow, last))
                        actual_payload, issues = committed_payload(root, workflow, latest_boundary, latest_resolution)
                        self.assertEqual(issues, [])
                        with self.subTest(publisher_s2_review_entry=stage):
                            if stage == "PRE_IMPLEMENT_TESTING":
                                self.assertEqual(latest_resolution["outcome"], "accepted")
                                self.assertEqual(actual_payload["proposed_event"], "baseline_ready")
                                self.assertFalse(any(b["state"] == "TESTING" for b, _ in records))
                                with self.assertRaisesRegex(CheckError, "^Event/target not uniquely defined in authoritative state model$") as refused:
                                    transition_edge(root, persisted, "tests_passed", "CODE_REVIEW")
                            else:
                                self.assertEqual(latest_resolution["outcome"], "failed")
                                self.assertFalse(result["ordinary_success"])
                                self.assertEqual(actual_payload["proposed_event"], "testing_blocked")
                                delivered = pointer(root, workflow, receipt["tester_delivery"])
                                self.assertEqual(delivered["status"], "blocked")
                                self.assertEqual(delivered["failures"][0]["classification"], "environment_or_tooling")
                                with self.assertRaisesRegex(CheckError, "^Ordinary accepted return differs from proposed event$") as refused:
                                    advance("tests_passed", "CODE_REVIEW")
                            self.assertEqual(refused.exception.code, "candidate_transition_invalid")
                            self.assertEqual((root/state_ref).read_bytes(), original_state)
                        if stage == "TESTING":
                            return
                    if publisher_s2 and (review or (publisher_s2 in ("indexed", "failure") and stage == "IMPLEMENTATION")):
                        if review:
                            self.assertEqual(persisted["execution"]["review_cycle"], 1)
                        elif publisher_s2 == "failure":
                            self.assertFalse(result["ordinary_success"])
                            self.assertIsNone(persisted["execution"]["project_knowledge"].get("outstanding_boundary"))
                        return
                    if logical_staging and not review and intent["knowledge_intent"]["staging_schedule"] is not None:
                        committed=json.loads((root/resolution_request["receipt"]["ref"]).read_bytes())
                        self.assertIn("unit_debt",committed)
                        if stage=="PRE_IMPLEMENT_TESTING":
                            self.assertEqual(committed["unit_debt"]["disposition"],"deferred")
                            self.assertTrue(committed["pending"])
                            if capture_pre_revision and visits[stage]>1:
                                migrated=json.loads((root/req["plan_check"]["ref"]).read_bytes())["unit_revision"]
                                self.assertEqual(committed["unit_debt"]["migration_digest"],canonical_digest(migrated))
                                self.assertEqual(committed["unit_debt"]["pending_before"],
                                                 migrated["logical_debt_migration"]["pending"])
                        elif stage=="IMPLEMENTATION":
                            if early_unit:
                                self.assertEqual(committed["unit_debt"]["disposition"],"deferred")
                                self.assertTrue(committed["pending"])
                                self.assertIn("execution_unit_completion",committed)
                                if logical_staging is True:
                                    from knowledge_execution_units import partial_unit_frontier
                                    state_bytes=(root/state_ref).read_bytes()
                                    frontier=partial_unit_frontier(root,persisted)
                                    self.assertFalse(frontier["revision_authorized"])
                                    self.assertFalse(frontier["transition_authorized"])
                                    self.assertEqual(frontier["accepted_unit_receipts"],{"TASK-001":resolution_request["receipt"]})
                                    self.assertEqual(frontier["unfinished_required_units"],["TASK-002"])
                                    self.assertEqual(frontier["unit_attempts"]["TASK-001"]["remaining_original_attempts"],0)
                                    self.assertEqual(frontier["unit_attempts"]["TASK-002"]["consumed_attempts"],0)
                                    self.assertEqual(frontier["pending"],committed["unit_debt"]["pending_after"])
                                    self.assertEqual((root/state_ref).read_bytes(),state_bytes)
                                    path=root/source
                                    original=path.read_bytes()
                                    try:
                                        path.write_bytes(original+b"# uncommitted frontier drift")
                                        with self.assertRaises(CheckError):
                                            partial_unit_frontier(root,persisted)
                                        self.assertEqual((root/state_ref).read_bytes(),state_bytes)
                                    finally:
                                        path.write_bytes(original)
                                if logical_staging=="skip_frontier":
                                    skip_predecessor=resolution_request["receipt"]
                                    skip_identity=committed["execution_unit_completion"]["snapshot"][source]
                                before=(root/state_ref).read_bytes()
                                with self.assertRaises(CheckError):
                                    advance("implementation_ready","TESTING")
                                self.assertEqual((root/state_ref).read_bytes(),before)
                                retry={**dispatch,"dispatch_id":did+"-redispatch"}
                                with self.assertRaises(CheckError):
                                    prepare(root,persisted,{"dispatch":save(prefix+"redispatch.json",retry),
                                                           "allowed_paths":[source]})
                                continue
                            if early_peer:
                                self.assertEqual(committed["unit_debt"]["disposition"],"deferred")
                                self.assertTrue(committed["pending"])
                                self.assertIn("unit_handover",committed)
                                self.assertEqual("execution_unit_completion" in committed,success)
                                before=(root/state_ref).read_bytes()
                                with self.assertRaises(CheckError):
                                    advance("implementation_ready","TESTING")
                                self.assertEqual((root/state_ref).read_bytes(),before)
                                if not success:
                                    writer_dispatch={**dispatch,"dispatch_id":did+"-premature-writer","execution_unit_id":"TASK-002"}
                                    with self.assertRaises(CheckError):
                                        prepare(root,persisted,{"dispatch":save(prefix+"premature-writer-after-fail.json",writer_dispatch),
                                                               "allowed_paths":[expanded_source]+knowledge_paths})
                                    self.assertEqual((root/state_ref).read_bytes(),before)
                                continue
                            self.assertEqual(committed["unit_debt"]["disposition"],
                                             "reconciled" if success or post_unit else "writer_failed_pending")
                            self.assertEqual(bool(committed["pending"]),not success and not post_unit)
                            if logical_staging=="shared" or post_unit and not later_first:
                                self.assertIn("unit_handover",committed)
                            if logical_staging=="skip_frontier":
                                if post_unit:
                                    handover=committed["unit_handover"]
                                    self.assertEqual(handover["predecessors"],{source:skip_predecessor})
                                    self.assertEqual(handover["before"],{source:skip_identity})
                                    self.assertNotEqual(handover["after"],handover["before"])
                                    skip_identity=handover["after"][source]
                                else:
                                    from knowledge_execution_units import unit_snapshot
                                    self.assertNotIn("unit_handover",committed)
                                    self.assertEqual(unit_snapshot(root,[source]),{source:skip_identity})
                            if not success:
                                self.assertNotIn("execution_unit_completion",committed)
                                before=(root/state_ref).read_bytes()
                                if logical_staging is True:
                                    from knowledge_execution_units import partial_unit_frontier
                                    frontier=partial_unit_frontier(root,persisted)
                                    writer=frontier["unit_attempts"]["TASK-002"]
                                    self.assertEqual(writer["status"],"failed")
                                    self.assertEqual(writer["consumed_attempts"],1)
                                    self.assertEqual(writer["remaining_original_attempts"],1)
                                    self.assertEqual(writer["attempts"][-1]["receipt"],resolution_request["receipt"])
                                    self.assertEqual(frontier["pending"],committed["unit_debt"]["pending_after"])
                                    self.assertEqual((root/state_ref).read_bytes(),before)
                                with self.assertRaises(CheckError):
                                    advance("implementation_ready","TESTING")
                                self.assertEqual((root/state_ref).read_bytes(),before)
                                continue
                            self.assertIn("execution_unit_completion",committed)
                            if (logical_staging in ("post_shared","skip_frontier") and not post_unit
                                    or logical_staging=="same_side" and not later_peer):
                                # Accepted writer or first later owner does not
                                # settle remaining mandatory production work.
                                before=(root/state_ref).read_bytes()
                                with self.assertRaises(CheckError):
                                    advance("implementation_ready","TESTING")
                                self.assertEqual((root/state_ref).read_bytes(),before)
                                continue
                    if revision_debt_probe and success and stage in ("PRE_IMPLEMENT_TESTING","IMPLEMENTATION"):
                        # Exercise the real candidate preflight on the same
                        # aggregate baseline, before and after knowledge writer.
                        # This is read-only and does not rebind/approve a plan.
                        from knowledge_activation import revision_feasibility
                        from knowledge_core import pointer as revision_pointer
                        current_intent=revision_pointer(root,workflow,persisted["execution"]["project_knowledge"]["intent"])
                        before=(root/state_ref).read_bytes()
                        findings=revision_feasibility(root,persisted,current_intent)
                        if stage=="PRE_IMPLEMENT_TESTING":
                            self.assertEqual([x["code"] for x in findings],["staging_schedule_required"])
                            self.assertIn("insufficient unused",findings[0]["detail"])
                        else:
                            self.assertEqual(findings,[])
                        self.assertEqual((root/state_ref).read_bytes(),before)
                    if idle_operational_stage==stage:
                        from check_knowledge_targets import canonical_digest as operational_digest
                        import knowledge_worktree as operational_worktree
                        k=persisted["execution"]["project_knowledge"]
                        boundaries=copy.deepcopy(k["boundary_history"])
                        outputs=copy.deepcopy(persisted["metadata"]["raw_context"]["agent_outputs"])
                        self.assertEqual(resolution["outcome"],"accepted")
                        ordinary=copy.deepcopy(persisted)
                        ordinary["execution"]["blocker"]={"resume_target":stage,"reason":"fixture external runner unavailable"}
                        ordinary_update(ordinary,"w01a-operational-blocker")
                        before=(root/state_ref).read_bytes()
                        diagnostic=save(prefix+"operational-diagnostic.json",{"observed":"fixture runner unavailable"})
                        value={"contract":"knowledge-core-operational-blocker/v1","workflow_id":workflow,
                               "from_state":stage,"classification":"environment_or_tooling",
                               "reason":persisted["execution"]["blocker"]["reason"],"state_sha256":sha256(before),
                               "history_digest":operational_digest(persisted["history"]),"intent":k["intent"],
                               "boundary_history_digest":operational_digest(boundaries),"diagnostic":diagnostic}
                        proof=save(prefix+"operational-proof.json",value)
                        with self.assertRaisesRegex(CheckError,"Ordinary accepted return differs from proposed event"):
                            advance("blocked","BLOCKED")
                        stale=save(prefix+"stale-operational-proof.json",{**value,"state_sha256":"0"*64})
                        with self.assertRaisesRegex(CheckError,"differs from exact idle frontier"):
                            advance("blocked","BLOCKED",operational_blocker=stale)
                        with self.assertRaises(CheckError):
                            advance("implementation_ready","TESTING",operational_blocker=proof)
                        lease=root/operational_worktree.REF
                        self.assertFalse(lease.exists())
                        lease.write_bytes(b"{}")
                        try:
                            with self.assertRaisesRegex(CheckError,"no retained worktree lease"):
                                advance("blocked","BLOCKED",operational_blocker=proof)
                            self.assertEqual((root/state_ref).read_bytes(),before)
                        finally:
                            lease.unlink()
                        advance("blocked","BLOCKED",operational_blocker=proof)
                        self.assertEqual(persisted["execution"]["project_knowledge"]["boundary_history"],boundaries)
                        self.assertEqual(persisted["metadata"]["raw_context"]["agent_outputs"],outputs)
                        with self.assertRaisesRegex(CheckError,"Live binding"):
                            retained_binding(root,persisted,{})
                        advance("resume_implementation","IMPLEMENTATION")
                        self.assertEqual(persisted["execution"]["project_knowledge"]["boundary_history"],boundaries)
                        self.assertEqual(persisted["metadata"]["raw_context"]["agent_outputs"],outputs)
                        # Normal readiness and final completion still use the
                        # original accepted return and existing full gates.
                    if idle_cancel_stage==stage:
                        import knowledge_worktree as worktree
                        from knowledge_transition import proposal
                        from check_knowledge_targets import canonical_digest as cancel_history_digest
                        k=persisted["execution"]["project_knowledge"]
                        before=(root/state_ref).read_bytes()
                        outputs=copy.deepcopy(persisted["metadata"]["raw_context"]["agent_outputs"])
                        boundaries=copy.deepcopy(k["boundary_history"])
                        testing=copy.deepcopy(persisted["testing"])
                        debt_receipt=None
                        if logical_staging:
                            self.assertEqual(stage,"PRE_IMPLEMENT_TESTING")
                            debt_receipt=resolution_request["receipt"]
                            debt_raw=(root/debt_receipt["ref"]).read_bytes()
                            debt_value=json.loads(debt_raw)
                            self.assertTrue(debt_value["pending"])
                            self.assertEqual(debt_value["unit_debt"]["disposition"],"deferred")
                            self.assertFalse((root/INDEX).exists())
                            self.assertFalse((root/doc).exists())
                            retained_test=(root/verification).read_bytes()
                        value={"contract":"knowledge-core-user-cancellation/v1","workflow_id":workflow,
                               "from_state":stage,"decision":"cancel","state_sha256":sha256(before),
                               "history_digest":cancel_history_digest(persisted["history"]),"intent":k["intent"],
                               "boundary_history_tail":boundaries[-1:],"user_message":"Fixture user explicitly requests cancellation"}
                        proof=save(prefix+"cancel-confirmation.json",value)
                        with self.assertRaisesRegex(CheckError,"requires explicit cancellation confirmation"):
                            advance("cancelled","CANCELLED")
                        stale=save(prefix+"stale-cancel-confirmation.json",{**value,"state_sha256":"0"*64})
                        with self.assertRaisesRegex(CheckError,"differs from exact idle frontier"):
                            advance("cancelled","CANCELLED",cancel_confirmation=stale)
                        with self.assertRaisesRegex(CheckError,"Live binding"):
                            retained_binding(root,persisted,{})
                        # A retained lease or parent marker must block even with
                        # a fresh user confirmation. The attempted cancellation
                        # never changes the original state bytes.
                        for marker in (worktree.REF,folder+"core-parent-live.json"):
                            path=root/marker
                            self.assertFalse(path.exists())
                            path.write_bytes(b"{}")
                            try:
                                with self.assertRaises(CheckError):
                                    advance("cancelled","CANCELLED",cancel_confirmation=proof)
                                self.assertEqual((root/state_ref).read_bytes(),before)
                            finally:
                                path.unlink()
                        # Simulate an outstanding core boundary at the proposal
                        # layer; the real publisher also validates persisted state.
                        invalid=copy.deepcopy(persisted)
                        invalid["execution"]["project_knowledge"]["outstanding_boundary"]=active
                        with self.assertRaisesRegex(CheckError,"Resolve outstanding core work"):
                            proposal(root,invalid,{})
                        advance("cancelled","CANCELLED",cancel_confirmation=proof)
                        self.assertEqual(persisted["status"],"cancelled")
                        self.assertEqual(persisted["testing"],testing)
                        self.assertEqual(persisted["metadata"]["raw_context"]["agent_outputs"],outputs)
                        self.assertEqual(persisted["execution"]["project_knowledge"]["boundary_history"],boundaries)
                        self.assertEqual(historical(root,persisted)["resolution_count"],len(boundaries))
                        terminal=(root/state_ref).read_bytes()
                        # The original user evidence is immutable.
                        raw=(root/proof["ref"]).read_bytes()
                        try:
                            (root/proof["ref"]).write_bytes(b"{}")
                            with self.assertRaises(CheckError):
                                historical(root,persisted)
                        finally:
                            (root/proof["ref"]).write_bytes(raw)
                        diagnostic=retained_binding(root,persisted,{})["diagnostic"]
                        wrong=save(prefix+"wrong-owner-release.json",{**diagnostic,"owner":"e"*64})
                        with self.assertRaises(CheckError):
                            recover_binding(root,state_ref,sha256(terminal),{"diagnostic":wrong})
                        self.assertIsNotNone(current_binding(root,workflow))
                        release=save(prefix+"terminal-release.json",diagnostic)
                        for outcome in ("binding_recovered","binding_already_recovered"):
                            self.assertEqual(recover_binding(root,state_ref,sha256(terminal),{"diagnostic":release})["outcome"],outcome)
                            self.assertEqual((root/state_ref).read_bytes(),terminal)
                        self.assertIsNone(current_binding(root,workflow))
                        if debt_receipt:
                            self.assertEqual((root/debt_receipt["ref"]).read_bytes(),debt_raw)
                            self.assertEqual((root/verification).read_bytes(),retained_test)
                            self.assertFalse((root/INDEX).exists())
                            self.assertFalse((root/doc).exists())
                            self.assertIsNone(persisted["execution"]["project_knowledge"]["completion"])
                            remove_git_dir(root/".git")
                            self.assertEqual(historical(root,persisted)["resolution_count"],len(boundaries))
                        return "idle_cancelled"
                    if implementation_refusal_stop and stage=="IMPLEMENTATION":
                        # Reproduce incident B using the actual unprofiled v6
                        # publisher and accepted return, not a fabricated failure.
                        k=persisted["execution"]["project_knowledge"]
                        self.assertNotIn("contract_profile",k)
                        self.assertEqual(resolution["outcome"],"accepted")
                        self.assertEqual(payload["proposed_event"],"implementation_ready")
                        history=copy.deepcopy(k["boundary_history"])
                        outputs=copy.deepcopy(persisted["metadata"]["raw_context"]["agent_outputs"])
                        self.assertIsNone(k.get("outstanding_boundary"))
                        denied_dispatch=copy.deepcopy(dispatch)
                        denied_dispatch["dispatch_id"]="w01a-next-unit"
                        denied={"dispatch":save(prefix+"denied-dispatch.json",denied_dispatch),
                                "allowed_paths":request["allowed_paths"]}
                        with self.assertRaises(CheckError) as error:
                            prepare(root,persisted,denied)
                        self.assertEqual(error.exception.code,"retry_predecessor_invalid")
                        ordinary=copy.deepcopy(persisted)
                        ordinary["execution"]["blocker"]={"resume_target":stage,"reason":"fixture second unit admission denied"}
                        ordinary_update(ordinary,"w01a-blocker")
                        # Existing event agreement remains strict without proof.
                        with self.assertRaisesRegex(CheckError,"Ordinary accepted return differs from proposed event"):
                            advance("blocked","BLOCKED")
                        proof=admission_refusal(root,persisted,denied)
                        self.assertEqual(proof["code"],"retry_predecessor_invalid")
                        self.assertFalse(proof["transition_authorized"])
                        proof_ref=save(prefix+"admission-refusal.json",proof)
                        # The same proof cannot authorize a normal success event.
                        with self.assertRaises(CheckError):
                            advance("implementation_ready","TESTING",admission_refusal=proof_ref)
                        advance("blocked","BLOCKED",admission_refusal=proof_ref)
                        advance("cancelled","CANCELLED")
                        self.assertEqual(persisted["status"],"cancelled")
                        self.assertEqual(persisted["execution"]["project_knowledge"]["boundary_history"],history)
                        self.assertEqual(persisted["metadata"]["raw_context"]["agent_outputs"],outputs)
                        self.assertEqual(historical(root,persisted)["resolution_count"],len(history))
                        return
                    if review:
                        self.assertEqual(persisted["execution"]["review_cycle"],old_cycle+(1 if event!="blocked" else 0))
                        with self.assertRaises(CheckError):
                            publish_update(root,state_ref,before["sha256"],"review-commit",resolution_request)
                if lifecycle:
                    targets={"PREPARE_CODEBASE":"PRE_IMPLEMENT_TESTING","PRE_IMPLEMENT_TESTING":"IMPLEMENTATION","IMPLEMENTATION":"TESTING","TESTING":"CODE_REVIEW","CODE_REVIEW":"COMPLETED","REMEDIATION":"TESTING"}
                    target=targets[stage]
                    if harness_post_retry and stage=="TESTING" and passed_event=="testing_blocked":
                        ordinary=copy.deepcopy(persisted)
                        ordinary["execution"]["blocker"]={"resume_target":"TESTING","reason":"fixture runner unavailable"}
                        ordinary_update(ordinary,"record-post-blocker")
                        advance("testing_blocked","BLOCKED")
                        advance("resume_testing","TESTING")
                        self.assertEqual(persisted["testing"]["cycle"],first_post[1])
                        if harness_post_retry=="exhausted" and visits[stage]==2:
                            from knowledge_core import closed
                            # Both attempts are genuinely settled; open a fresh
                            # transport token, but do not charge a logical attempt.
                            opened=stage_tool("open","--case-id","VP-001","--requirement-id","REQ-001",
                                "--testing-source-state",persisted["testing"]["source_state"],
                                "--report",persisted["artifacts"]["implementation_report"])
                            self.assertTrue(opened["valid"])
                            persisted=json.loads((root/state_ref).read_bytes())
                            k=persisted["execution"]["project_knowledge"]
                            before_history=copy.deepcopy(k["boundary_history"])
                            before_outputs=copy.deepcopy(persisted["metadata"]["raw_context"]["agent_outputs"])
                            records=closed(root,workflow,k)
                            self.assertEqual([e["outcome"] for b,e in records if b["state"]=="TESTING"],["failed","failed"])
                            exhausted=copy.deepcopy(dispatch)
                            exhausted["dispatch_id"]="testing-exhausted-3"
                            denied={"dispatch":save(folder+"exhausted-dispatch.json",exhausted),"allowed_paths":[verification]}
                            before=(root/state_ref).read_bytes()
                            with self.assertRaises(CheckError) as caught:
                                prepare(root,persisted,denied)
                            self.assertEqual(caught.exception.code,"slot_attempts_exhausted")
                            self.assertEqual((root/state_ref).read_bytes(),before)
                            for index in (1,2):
                                if index==2:
                                    exhausted["dispatch_id"]="testing-exhausted-4"
                                    denied["dispatch"]=save(folder+"exhausted-dispatch-4.json",exhausted)
                                candidate=copy.deepcopy(persisted)
                                candidate["execution"]["blocker"]={"resume_target":"TESTING","reason":"fixture attempt budget exhausted"}
                                ordinary_update(candidate,"exhausted-blocker-"+str(index))
                                # Exclude only the exact proposal, observation,
                                # and decision pointers. Assert evidence delta.
                                evidence_dir=root/folder
                                names=set(p.name for p in evidence_dir.iterdir())
                                proposal=admission_refusal(root,persisted,denied)
                                self.assertEqual(proposal["code"],"slot_attempts_exhausted")
                                observation=save(folder+"exhausted-observation-"+str(index)+".json",
                                    {"contract":"knowledge-core-admission-observation/v1","observation":proposal["observation"]})
                                proposal["observation_pointer"]=observation
                                refusal=save(folder+"exhausted-refusal-"+str(index)+".json",proposal)
                                advance("testing_blocked","BLOCKED",admission_refusal=refusal)
                                added=set(p.name for p in evidence_dir.iterdir())-names
                                self.assertEqual(len(added),4,added)
                                self.assertTrue(any("transition-provenance" in name for name in added),added)
                                knowledge=persisted["execution"]["project_knowledge"]
                                self.assertEqual(knowledge["boundary_history"],before_history)
                                self.assertIsNone(knowledge.get("outstanding_boundary"))
                                self.assertIsNone(knowledge.get("dispatch_claim"))
                                self.assertEqual(persisted["metadata"]["raw_context"]["agent_outputs"],before_outputs)
                                self.assertEqual(persisted["testing"]["cycle"],first_post[1])
                                if index==1:
                                    advance("resume_testing","TESTING")
                                    with self.assertRaises(CheckError) as caught:
                                        prepare(root,persisted,denied)
                                    self.assertEqual(caught.exception.code,"slot_attempts_exhausted")
                            advance("cancelled","CANCELLED")
                            self.assertEqual(historical(root,persisted)["resolution_count"],4)
                            expected=sha256((root/state_ref).read_bytes())
                            diagnostic=save(folder+"exhausted-terminal-recovery.json",retained_binding(root,persisted,{})["diagnostic"])
                            self.assertEqual(recover_binding(root,state_ref,expected,{"diagnostic":diagnostic})["outcome"],"binding_recovered")
                            self.assertEqual(sha256((root/state_ref).read_bytes()),expected)
                            self.assertEqual(historical(root,persisted)["resolution_count"],4)
                            return
                    elif resume and passed_event=="blocked" and stage=="IMPLEMENTATION":
                        ordinary=copy.deepcopy(persisted)
                        ordinary["execution"]["blocker"]={"resume_target":"IMPLEMENTATION","reason":"fixture resolved blocker"}
                        ordinary_update(ordinary,"record-blocker")
                        advance("blocked","BLOCKED")
                        with self.assertRaisesRegex(CheckError,"recorded blocker resume_target"):
                            advance("resume_testing","TESTING")
                        advance("resume_implementation","IMPLEMENTATION")
                    elif revision and passed_event=="spec_or_scope_change_required":
                        advance(passed_event,"PLANNING")
                        old_approval=persisted["approval"]["knowledge_approval_ref"]
                        rebind()
                        if unit_revision:
                            self.assertNotEqual(intent["knowledge_intent"]["approval_ref"],old_approval)
                            self.assertEqual(persisted["current_state"],"PLAN_REVIEW")
                            advance("approved","PRE_IMPLEMENT_TESTING")
                        else:
                            self.assertEqual(intent["knowledge_intent"]["approval_ref"],old_approval)
                            with self.assertRaisesRegex(CheckError,"exact decision used for rebind"):
                                advance("plan_revision_ready","PRE_IMPLEMENT_TESTING")
                            advance("plan_revision_ready","PRE_IMPLEMENT_TESTING",revision_decision=req["revision_decision"])
                    elif advisor_only and review and visits[stage]==1:
                        check={"workflow_id":workflow,"mode":"checkpoint","status":"needs_resolution",
                               "problems":[],"outstanding":["advisor-concern-1"]}
                        with patch("knowledge_transition.verify_advisor_after_review",return_value=check):
                            with self.assertRaisesRegex(CheckError,"differs from proposed event"):
                                advance("findings_found","REMEDIATION")
                            # A mismatched current check cannot authorize remediation.
                            stale={**check,"outstanding":["stale"]}
                            with self.assertRaisesRegex(CheckError,"differs from current checkpoint"):
                                advance("findings_found","REMEDIATION",advisor_check=stale)
                            advance("findings_found","REMEDIATION",advisor_check=check)
                        self.assertEqual(payload["proposed_event"],"review_accepted")
                    elif passed_event=="findings_found":
                        target="REMEDIATION_APPROVAL" if expand_scope else ("REMEDIATION" if remediation=="production" else "TESTING")
                        advance(passed_event,target)
                        if expand_scope:
                            ordinary=copy.deepcopy(persisted)
                            ordinary["approval"].update(remediation_status="approved",requested_remediation_scope=[remediation_source],
                                approved_remediation_scope=[remediation_source],remediation_approval_ref="fixture-remediation-approval",
                                knowledge_approval_ref="fixture-remediation-approval")
                            if not active_v6:
                                ordinary_update(ordinary,"scope-expansion-approval")
                            rebind(expanded=True)
                            advance("approved","REMEDIATION")
                        if remediation=="test":
                            self.assertEqual(persisted["testing"]["source_state"],"TEST_REMEDIATION")
                    elif review:
                        completion=save(folder+"completion.json",complete(root,persisted))
                        if s_deferral:
                            # RR1 VP-005 (inline: each attempt drives `advance`, which owns `persisted`). Debt must equal the
                            # independently re-evaluated decisions in content and order, and the terminal report must show it.
                            from advisor_reconciliation_runtime import deferred_debt
                            from knowledge_correction_lineage import verify_state
                            from knowledge_retry_policy import pinned_policy
                            from knowledge_core import closed
                            intact_state=copy.deepcopy(persisted)
                            debt=deferred_debt(root,intact_state)
                            self.assertEqual([row["obligation_id"] for row in debt],["VP-001","VP-002"])
                            blocks=["\n".join((row["obligation_id"],row["impact"],row["owner"],row["revisit_condition"],
                                               "Yes, defer "+row["obligation_id"]+" exactly.")) for row in debt]
                            report_ref=folder+"final-report.md"
                            intact_report="# Final report\n\n"+"\n\n".join(blocks)+"\n"
                            def first_row(update):
                                return lambda kk: kk["deferred_obligations"][0].update(update)
                            cache_cases=[
                                ("all rows omitted",lambda kk: kk.pop("deferred_obligations")),
                                ("second row omitted",lambda kk: kk["deferred_obligations"].pop()),
                                ("rows reordered",lambda kk: kk["deferred_obligations"].reverse()),
                                ("extra row",lambda kk: kk["deferred_obligations"].append(
                                    {**kk["deferred_obligations"][-1],"obligation_id":"VP-EXTRA","key":"e"*64})),
                                ("same key, owner changed",first_row({"owner":"someone else"})),
                                ("same key, impact changed",first_row({"impact":"a different impact"})),
                                ("same key, revisit condition changed",first_row({"revisit_condition":"never"})),
                                ("same key, proof alias changed",lambda kk: kk["deferred_obligations"][0].update(
                                    proof={**kk["deferred_obligations"][0]["proof"],
                                           "ref":kk["deferred_obligations"][0]["proof"]["ref"]+".alias"})),
                                ("field omitted",lambda kk: kk["deferred_obligations"][0].pop("revisit_condition")),
                                ("cycle retyped",lambda kk: kk["deferred_obligations"][0].update(
                                    cycle=str(kk["deferred_obligations"][0]["cycle"]))),
                            ]
                            # Candidate verification (the production state reader) and the debt re-evaluation refuse every cache edit.
                            for label,mutate in cache_cases:
                                with self.subTest(cache=label):
                                    mutated=copy.deepcopy(intact_state)
                                    mk=mutated["execution"]["project_knowledge"]
                                    mutate(mk)
                                    with self.assertRaises(CheckError):
                                        deferred_debt(root,mutated)
                                    with self.assertRaises(CheckError):
                                        verify_state(root,workflow,mk,pinned_policy(root,mk,workflow,workflow_name=mutated["workflow_name"]),
                                                     closed(root,workflow,mk))
                            refusal_count=[0]
                            def refused_completion(label,state):
                                # Direct publisher attempt (advance's own request probes assume an intact state).
                                refusal_count[0]+=1
                                _,edges=model(root,name)
                                edge=next(e for e in edges if (e[0],e[1],e[3])==("CODE_REVIEW",passed_event,target))
                                value={"contract":"orchestrator-transition-decision/v1","workflow_id":workflow,
                                       "from_state":"CODE_REVIEW","event":passed_event,"to_state":target,"guard":edge[2],
                                       "rationale":"fixture ordinary evaluation","evidence":[checked],
                                       "approval_ref":state["approval"].get("knowledge_approval_ref")}
                                selected=json.loads((root/state["execution"]["project_knowledge"]["boundary_history"][-1]["ref"]).read_text(encoding="utf-8"))
                                value["evidence"].extend(selected[field] for field in ("return","acceptance","diagnostic"))
                                decision=save(folder+f"decision-refused-{refusal_count[0]}.json",value)
                                attempt_before=save(state_ref,state)
                                with self.subTest(completion=label):
                                    with self.assertRaises(CheckError):
                                        publish_transition(root,state_ref,attempt_before["sha256"],
                                            {"event":passed_event,"target":target,"decision":decision,"completion":completion})
                                    published=json.loads((root/state_ref).read_text(encoding="utf-8"))
                                    self.assertEqual(published["current_state"],"CODE_REVIEW")
                                    self.assertEqual(published["history"],state["history"])
                                save(state_ref,intact_state)
                            # Report slot absent: refused with the cache intact, and with the cache omitted together with it.
                            refused_completion("report slot absent",intact_state)
                            omitted_together=copy.deepcopy(intact_state)
                            omitted_together["execution"]["project_knowledge"].pop("deferred_obligations")
                            refused_completion("cache and report both omitted",omitted_together)
                            ws.write(report_ref,intact_report)
                            candidate=copy.deepcopy(persisted)
                            candidate["artifacts"]["final_report"]=report_ref
                            ordinary_update(candidate,"final-report-slot")
                            intact_state=copy.deepcopy(persisted)
                            completion=save(folder+"completion.json",complete(root,persisted))
                            # Intact report, edited cache: each edit isolated and refused by the real completion publisher.
                            for label,mutate in cache_cases:
                                mutated=copy.deepcopy(intact_state)
                                mutate(mutated["execution"]["project_knowledge"])
                                refused_completion("cache "+label,mutated)
                            # Intact cache, divergent or absent terminal report.
                            report_cases=[("second item omitted","# Final report\n\n"+blocks[0]+"\n"),
                                          ("verbatim approval omitted",intact_report.replace("Yes, defer VP-002 exactly.","")),
                                          ("items reordered","# Final report\n\n"+blocks[1]+"\n\n"+blocks[0]+"\n"),
                                          ("approval reworded",intact_report.replace("Yes, defer VP-001 exactly.","Yes, defer VP-001.")),
                                          ("report absent",None)]
                            try:
                                for label,text in report_cases:
                                    if text is None:
                                        (root/report_ref).unlink()
                                    else:
                                        ws.write(report_ref,text)
                                    refused_completion("report "+label,intact_state)
                            finally:
                                ws.write(report_ref,intact_report)
                        if tester_facade:
                            dependency_path=root/post_case_evidence["ref"]
                            dependency_bytes=dependency_path.read_bytes()
                            before_completion=(root/state_ref).read_bytes()
                            try:
                                dependency_path.write_bytes(dependency_bytes+b" ")
                                with self.assertRaises(CheckError):
                                    advance(passed_event,target,completion)
                                self.assertEqual((root/state_ref).read_bytes(),before_completion)
                            finally:
                                dependency_path.write_bytes(dependency_bytes)
                        advance(passed_event,target,completion)
                    else:
                        if tester_facade and stage=="TESTING":
                            dependency_path=root/post_case_evidence["ref"]
                            dependency_bytes=dependency_path.read_bytes()
                            before_transition=(root/state_ref).read_bytes()
                            try:
                                dependency_path.write_bytes(dependency_bytes+b" ")
                                with self.assertRaises(CheckError):
                                    advance(passed_event,target)
                                self.assertEqual((root/state_ref).read_bytes(),before_transition)
                            finally:
                                dependency_path.write_bytes(dependency_bytes)
                        if stage=="PRE_IMPLEMENT_TESTING":
                            manifest=root/persisted["artifacts"]["base_spec_test_manifest"]
                            original=manifest.read_bytes()
                            manifest.write_bytes(original+b" ")
                            try:
                                with self.assertRaisesRegex(CheckError,"Tester evidence differs|Delivery report/dependencies/workspace"):
                                    advance(passed_event,target)
                            finally:
                                manifest.write_bytes(original)
                        if stage=="PREPARE_CODEBASE":
                            manifest=root/persisted["artifacts"]["codebase_preparation_manifest"]
                            original=manifest.read_bytes()
                            manifest.write_bytes(original+b" ")
                            try:
                                with self.assertRaisesRegex(CheckError,"Preparation dependencies changed"):
                                    advance(passed_event,target)
                            finally:
                                manifest.write_bytes(original)
                        if s_deferral and stage=="TESTING":
                            # RR1 VP-005: the real failed POST (raw result stays failed) becomes an effective gate only
                            # through one individually recorded, exactly approved defer decision per shortfall.
                            from advisor_reconciliation_runtime import deferred_debt
                            from knowledge_core import closed
                            sfx=SLifecycle(self,root=root)
                            k=persisted["execution"]["project_knowledge"]
                            raw_boundary,raw_resolution=closed(root,workflow,k)[-1]
                            self.assertEqual((raw_boundary["state"],raw_resolution["outcome"]),("TESTING","failed"))
                            self.assertEqual(deferred_debt(root,persisted),[])         # no implied debt: no synthetic rows
                            self.assertNotIn("deferred_obligations",k)
                            with self.assertRaises(CheckError):
                                advance("tests_passed","CODE_REVIEW")                  # raw failure is not an effective gate yet
                            sfx.defer_decision("defer-vp001",raw_resolution["boundary"],"VP-001")
                            persisted=json.loads((root/state_ref).read_text(encoding="utf-8"))
                            with self.assertRaises(CheckError):
                                advance("tests_passed","CODE_REVIEW")                  # second shortfall not individually deferred
                            sfx.defer_decision("defer-vp002",raw_resolution["boundary"],"VP-002",owner="verification",
                                               impact="second nonblocking shortfall",revisit="after the next change")
                            persisted=json.loads((root/state_ref).read_text(encoding="utf-8"))
                            k=persisted["execution"]["project_knowledge"]
                            debt=deferred_debt(root,persisted)
                            self.assertEqual([row["obligation_id"] for row in debt],["VP-001","VP-002"])
                            self.assertEqual(k["deferred_obligations"],debt)
                            self.assertEqual(closed(root,workflow,k)[-1][1]["outcome"],"failed")  # raw result never rewritten
                        if logical_staging=="same_side" and stage=="IMPLEMENTATION":
                            self.assertTrue(later_peer and success)
                            advance(passed_event,target,probe_stale_aggregate=True)
                        else:
                            advance(passed_event,target)
        if s_deferral:
            # Terminal: the completed workflow replays with the intact report; edited cache or report cannot replay.
            from knowledge_recovery import historical as terminal_historical
            from knowledge_core import closed
            sfx=SLifecycle(self,root=root)
            self.assertEqual(persisted["current_state"],"COMPLETED")
            self.assertEqual(terminal_historical(root,persisted)["resolution_count"],len(stages))
            self.assertEqual(sfx.fresh_verify(historical=True),{"ok":True})
            self.assertEqual([row["outcome"] for _,row in closed(root,workflow,persisted["execution"]["project_knowledge"],historical=True)
                              if row["outcome"]!="accepted"],["failed"])
            terminal_report=root/persisted["artifacts"]["final_report"]
            report_bytes=terminal_report.read_bytes()
            try:
                terminal_report.write_bytes(report_bytes.replace(b"VP-002",b"VP-003"))
                with self.assertRaises(CheckError):
                    terminal_historical(root,persisted)
            finally:
                terminal_report.write_bytes(report_bytes)
            for label,mutate in ((("second row omitted"),lambda kk: kk["deferred_obligations"].pop()),
                                 (("owner changed, same key"),lambda kk: kk["deferred_obligations"][0].update(owner="someone else")),
                                 (("all rows omitted"),lambda kk: kk.pop("deferred_obligations"))):
                with self.subTest(terminal=label):
                    mutated=copy.deepcopy(persisted)
                    mutate(mutated["execution"]["project_knowledge"])
                    with self.assertRaises(CheckError):
                        terminal_historical(root,mutated)
            self.assertEqual(terminal_historical(root,persisted)["resolution_count"],len(stages))
        expected_count=2*len(stages) if full_matrix else (len(stages) if lifecycle else 12)
        if logical_staging:
            expected_count+=7 if logical_staging=="same_side" else 4 if logical_staging in ("post_shared","skip_frontier") else 2
        self.assertEqual(len(persisted["execution"]["project_knowledge"]["boundary_history"]),expected_count)
        self.assertIsNotNone(persisted["execution"]["project_knowledge"]["review"])
        if lifecycle:
            self.assertEqual(persisted["status"],"completed")
            self.assertEqual(persisted["current_state"],"COMPLETED")
            self.assertEqual(persisted["execution"]["project_knowledge"]["completion"],completion)
            self.assertEqual(historical(root,persisted)["resolution_count"],expected_count)
            if capture_pre_revision:
                from knowledge_core import pointer
                chain=[pointer(root,workflow,p,historical=True)
                       for p in persisted["execution"]["project_knowledge"]["intent_provenance"]]
                self.assertEqual(len(chain),1+int(capture_pre_revision)+int(capture_post_revision))
                for item in chain[1:1+int(capture_pre_revision)]:
                    proof=pointer(root,workflow,item["plan_check"],historical=True)["unit_revision"]
                    predecessor=root/proof["previous_result"]["ref"]
                    raw=predecessor.read_bytes()
                    try:
                        predecessor.write_bytes(raw+b" ")
                        with self.assertRaises(CheckError):
                            historical(root,persisted)
                    finally:
                        predecessor.write_bytes(raw)
                    self.assertEqual(historical(root,persisted)["resolution_count"],expected_count)
            if remediation_units or capture_post_revision:
                proof=json.loads((root/req["plan_check"]["ref"]).read_bytes())["unit_revision"]
                aggregate_path=root/proof["aggregate_transition"]["ref"]
                original=aggregate_path.read_bytes()
                try:
                    aggregate_path.write_bytes(original+b" ")
                    with self.assertRaises(CheckError):
                        historical(root,persisted)
                finally:
                    aggregate_path.write_bytes(original)
                self.assertEqual(historical(root,persisted)["resolution_count"],expected_count)
            if planning_trace and (revision or remediation_units):
                # The earlier implementation-plan snapshot is independently
                # authoritative even after a revised plan replaces its alias.
                for slot in (("implementation_plan","tasks","verification_plan") if verification_reapproval
                             else ("implementation_plan","tasks") if remediation_units else ("implementation_plan",)):
                    old_snapshot=root/trace["sources"][slot]["snapshot"]["ref"]
                    original=old_snapshot.read_bytes()
                    try:
                        old_snapshot.write_bytes(original+b" ")
                        with self.assertRaises(CheckError):
                            historical(root,persisted)
                    finally:
                        old_snapshot.write_bytes(original)
                    self.assertEqual(historical(root,persisted)["resolution_count"],expected_count)
            if planning_trace:
                # Historical replay consumes the exact approved source snapshot,
                # not a new projection derived from mutable planning aliases.
                pair=trace["sources"]["spec"]
                snapshot_path=root/pair["snapshot"]["ref"]
                original=snapshot_path.read_bytes()
                try:
                    snapshot_path.write_bytes(original+b" ")
                    with self.assertRaises(CheckError):
                        historical(root,persisted)
                finally:
                    snapshot_path.write_bytes(original)
                self.assertEqual(historical(root,persisted)["resolution_count"],expected_count)
            if tester_facade:
                # Historical verification must use the retained snapshot,
                # not the mutable POST case evidence alias.
                dependency_path=root/post_case_evidence["ref"]
                dependency_bytes=dependency_path.read_bytes()
                snapshot=root/(folder+"core-artifact-"+post_case_evidence["sha256"]+".bin")
                snapshot_bytes=snapshot.read_bytes()
                try:
                    dependency_path.unlink()
                    self.assertEqual(historical(root,persisted)["resolution_count"],expected_count)
                    snapshot.write_bytes(snapshot_bytes+b" ")
                    with self.assertRaises(CheckError):
                        historical(root,persisted)
                finally:
                    snapshot.write_bytes(snapshot_bytes)
                    dependency_path.write_bytes(dependency_bytes)
                self.assertEqual(historical(root,persisted)["resolution_count"],expected_count)
            if logical_staging:
                # The terminal reader must accept the exact approved v2
                # schedule, but not a later edit to the immutable schedule.
                schedule_path=root/staging
                original_schedule=schedule_path.read_bytes()
                altered_schedule=json.loads(original_schedule)
                altered_schedule["writer_unit_id"]="TASK-001"
                try:
                    schedule_path.write_bytes(canonical_bytes(altered_schedule))
                    with self.assertRaises(CheckError):
                        historical(root,persisted)
                finally:
                    schedule_path.write_bytes(original_schedule)
                self.assertEqual(historical(root,persisted)["resolution_count"],expected_count)
            history=persisted["execution"]["project_knowledge"]["boundary_history"]
            snapshots=[]
            for ptr in history:
                item=json.loads((root/ptr["ref"]).read_text(encoding="utf-8"))
                snapshots.extend(item.get("artifact_snapshots",[]))
            self.assertTrue(snapshots)
            if protected_delivery or closure_unindexed=="default":
                # All committed raw inputs must remain verifiable without
                # original aliases, including pointers in ordinary decisions.
                records=[json.loads((root/ptr["ref"]).read_text(encoding="utf-8")) for ptr in history]
                candidate=(json.loads((root/records[0]["result_candidate"]["ref"]).read_text(encoding="utf-8"))
                           if protected_delivery else json.loads((root/records[0]["finalization_journal"]["ref"]).read_text(encoding="utf-8"))["normalized_return"])
                aliases={}
                for item in records:
                    for field in ("return","acceptance","diagnostic"):
                        original=root/item[field]["ref"]
                        aliases[original]=original.read_bytes()
                compile_snapshots=[]
                if closure_unindexed in ("all","default") and preparation:
                    for item in records:
                        j=json.loads((root/item["finalization_journal"]["ref"]).read_bytes())
                        compile_evidence=j.get("normalized_return",{}).get("compile_evidence")
                        if compile_evidence:
                            compile_path=root/compile_evidence["original"]["ref"]
                            aliases[compile_path]=compile_path.read_bytes()
                            compile_snapshots.append(root/compile_evidence["snapshot"]["ref"])
                    self.assertTrue(compile_snapshots)
                try:
                    for i,original in enumerate(aliases):
                        if i%2:
                            original.write_bytes(b"later alias bytes")
                        else:
                            original.unlink()
                    self.assertEqual(historical(root,persisted)["resolution_count"],expected_count)
                    for field in ("raw_snapshot","acceptance_snapshot","ordinary_snapshot"):
                        target=root/candidate[field]["ref"]
                        content=target.read_bytes()
                        try:
                            target.write_bytes(b"tampered committed snapshot")
                            with self.assertRaises(CheckError):
                                historical(root,persisted)
                        finally:
                            target.write_bytes(content)
                    for target in compile_snapshots:
                        content=target.read_bytes()
                        try:
                            target.write_bytes(b"tampered compile snapshot")
                            with self.assertRaises(CheckError):
                                historical(root,persisted)
                        finally:
                            target.write_bytes(content)
                    self.assertEqual(historical(root,persisted)["resolution_count"],expected_count)
                finally:
                    for original,content in aliases.items():
                        original.write_bytes(content)
            transitions=persisted["execution"]["project_knowledge"]["transition_provenance"]
            self.assertTrue(transitions)
            altered=copy.deepcopy(persisted)
            altered["execution"]["project_knowledge"]["transition_provenance"].pop()
            with self.assertRaises((CheckError, ValueError) if s_profile else CheckError):
                historical(root,altered)
            if active_v6:
                # Removing both review-check pointers while retaining matching
                # hashes must not downgrade an activated record to staged history.
                altered=copy.deepcopy(persisted)
                entry=altered["history"][0]
                self.assertEqual(entry["to_state"],"PLAN_REVIEW")
                old_decision=json.loads((root/entry["ordinary_decision"]["ref"]).read_text(encoding="utf-8"))
                old_decision.pop("plan_check")
                entry["ordinary_decision"]=save(folder+"omitted-review-check.json",old_decision)
                old_proof=json.loads((root/transitions[0]["ref"]).read_text(encoding="utf-8"))
                old_proof.pop("review_plan_check")
                old_proof["entry"]=entry
                altered["execution"]["project_knowledge"]["transition_provenance"][0]=save(folder+"omitted-review-proof.json",old_proof)
                with self.assertRaises((CheckError, ValueError) if s_profile else CheckError):
                    historical(root,altered)
                # Independently exercise the historical transition reader, since
                # the full audit can refuse earlier at the intent-history hash.
                from knowledge_transition_history import verify as verify_transitions
                with self.assertRaisesRegex(CheckError,"mandatory preapproval plan check"):
                    verify_transitions(root,altered,{},[])
            older=next(p for p in snapshots if p["original"]["ref"].endswith("pre-test-report.md"))
            current=root/older["original"]["ref"]
            current.write_bytes(b"later canonical report")
            self.assertEqual(historical(root,persisted)["resolution_count"],expected_count)
            target=root/older["snapshot"]["ref"]
            raw=target.read_bytes()
            target.write_bytes(b"tampered snapshot")
            with self.assertRaises(CheckError):
                historical(root,persisted)
            target.write_bytes(raw)
            self.assertEqual(persisted["execution"]["review_cycle"],(2 if remediation else 1) if active_v6 else (3 if remediation else 2))
            if capture=="greenfield":
                self.assertTrue((root/INDEX).is_file())
                self.assertTrue((root/doc).is_file())
                receipt=json.loads((root/completion["ref"]).read_text(encoding="utf-8"))
                self.assertEqual(receipt["outcome"],"passed")
            elif capture=="no-capture":
                self.assertFalse((root/INDEX).exists())
                receipt=json.loads((root/completion["ref"]).read_text(encoding="utf-8"))
                self.assertEqual(receipt["outcome"],"enabled_no_capture_required")
            if active_v6:
                validator=subprocess.run([sys.executable,str(REPO_ROOT/".agents/scripts/validate_runtime_state.py"),"--root",str(root),"--state",state_ref],capture_output=True,text=True)
                self.assertEqual(validator.returncode,0,validator.stdout+validator.stderr)
                verified=subprocess.run([sys.executable,str(REPO_ROOT/".agents/scripts/knowledge_runtime.py"),"--root",str(root),"--state",state_ref,"--phase","verify"],capture_output=True,text=True)
                self.assertEqual(verified.returncode,0,verified.stdout+verified.stderr)
            if harness_lifecycle:
                from knowledge_core import closed
                records=closed(root,workflow,persisted["execution"]["project_knowledge"],historical=True)
                if harness_post_retry:
                    tests=[(b,e) for b,e in records if b["state"]=="TESTING"]
                    self.assertEqual([b["attempt"] for b,e in tests],[1,2])
                    self.assertEqual([e["outcome"] for b,e in tests],["failed","accepted"])
                    self.assertEqual(tests[0][0]["slot_id"],tests[1][0]["slot_id"])
                    # A content-addressed replacement of the writer resolution
                    # must not create an apparently valid retry lineage.
                    altered=copy.deepcopy(persisted)
                    knowledge=altered["execution"]["project_knowledge"]
                    index=next(i for i,(b,e) in enumerate(records) if b["state"]=="IMPLEMENTATION")
                    writer=copy.deepcopy(records[index][1])
                    writer_receipt=json.loads((root/writer["receipt"]["ref"]).read_bytes())
                    writer_receipt["ordinary_success"]=False
                    writer["receipt"]=save(folder+"tampered-writer-receipt.json",writer_receipt)
                    writer["outcome"]="failed"
                    knowledge["boundary_history"][index]=save(folder+"tampered-writer-resolution.json",writer)
                    for entry in knowledge["results"]:
                        if entry["dispatch_id"]==writer["dispatch_id"]:
                            entry["evidence"]=writer["receipt"]
                    with self.assertRaises(CheckError):
                        historical(root,altered)
                    self.assertEqual(historical(root,persisted)["resolution_count"],expected_count)
                else:
                    self.assertEqual([len(e.get("correction_lineage",[])) for b,e in records],
                                     [0]*len(records) if closure_unindexed=="default" else [1,1,0,0])
                expected=sha256((root/state_ref).read_bytes())
                if harness_post_retry:
                    diagnostic=save(folder+"terminal-binding-recovery.json",retained_binding(root,persisted,{})["diagnostic"])
                    result=recover_binding(root,state_ref,expected,{"diagnostic":diagnostic})
                    self.assertEqual(result["outcome"],"binding_recovered")
                else:
                    # Binding absence cannot replace the independent terminal-history audit.
                    from knowledge_lifecycle import binding_ref
                    (root/binding_ref(root,workflow)).unlink()
                    proof=root/persisted["execution"]["project_knowledge"]["transition_provenance"][-1]["ref"]
                    proof_bytes=proof.read_bytes()
                    try:
                        proof.write_bytes(b"tampered terminal provenance")
                        with self.assertRaises(CheckError):
                            historical(root,persisted)
                    finally:
                        proof.write_bytes(proof_bytes)
                    self.assertEqual(sha256((root/state_ref).read_bytes()),expected)
                self.assertIsNone(current_binding(root,workflow))
                self.assertEqual(sha256((root/state_ref).read_bytes()),expected)
                self.assertEqual(historical(root,persisted)["resolution_count"],expected_count)
        if lifecycle and open_capture is not None:
            open_capture("terminal", persisted["current_state"], root)

_CORE_CAPTURES = {}
S_NATIVE_MANIFEST = {}

def core_lifecycle_captures(s_limits=None, s_correct=False, s_root=False, s_session=None, s_guard=False, s_recovery=False):
    """DEC-003: real active-v6 core workspace snapshots, built once per process.

    One run_stages(lifecycle=True, active_v6=True) drive; the workspace is
    copied at each PRE/TESTING open (no transport yet, no outstanding boundary)
    and at each tester close point (open transport, claimed boundary, sealed
    report artifacts). Test classes copy a snapshot per test and mutate only
    their own copy; the lifecycle itself is never re-run per test.

    ``s_limits`` (a per-workflow tightening mapping, possibly empty) drives the same
    lifecycle from a genuinely bootstrapped isolated S delivery (exact pristine fragment
    published through knowledge_bootstrap under the fixture-local writer switch), naming its
    captures with an ``s_`` prefix.
    """
    s_profile = s_limits is not None  # isolated S: flex-v2 with the given per-workflow tightening
    key = (("s:" + json.dumps(s_limits, sort_keys=True)) + (":corrected" if s_correct else "") + (":rooted" if s_root else "")
           + (":guard:" + str(s_correct) + ":" + str(s_session) if s_guard else "") + (":recovery" if s_recovery else "")) if s_profile else "core"
    if key in _CORE_CAPTURES:
        return _CORE_CAPTURES[key]["captures"]
    import atexit
    import tempfile
    from pathlib import Path
    class _LifecycleShell(unittest.TestCase):
        def runTest(self):
            pass
    shell = _LifecycleShell()
    holder = {}
    def open_capture(point, stage, root, extra=None):
        target = Path(tempfile.mkdtemp(prefix="core-lifecycle-"))
        target.rmdir()
        shutil.copytree(root, target)
        name = ("s_" if s_profile else "") + f"{point}_{stage.lower()}"
        holder[name] = target
        if extra is not None:
            S_NATIVE_MANIFEST[name] = extra
    # The shell never runs, so its own Workspace cleanup never fires; sweep
    # the snapshot copies at process exit (git object files are read-only).
    atexit.register(_discard_captures, key, holder)
    if s_profile:
        with s_writer_enabled():
            try:
                CandidateIntegrationTests.run_stages(shell, lifecycle=True, active_v6=True, open_capture=open_capture,
                                                s_profile=True, s_limits=s_limits, s_correct=s_correct,
                                                s_session=s_session, s_guard=s_guard, local_operator=s_recovery,
                                                s_prelude=(lambda root: SLifecycle(shell, root=root).publish(
                                                    "record-correction-decision",
                                                    {"decision": SLifecycle(shell, root=root).classify_independent(
                                                        "root-genesis", "FORMAT-R")})) if s_root else None)
            except SNativeStop:
                pass
    else:
        CandidateIntegrationTests.run_stages(shell, lifecycle=True, active_v6=True,
                                            open_capture=open_capture)
    _CORE_CAPTURES[key] = {"captures": holder, "shell": shell}
    return holder

def _discard_captures(key, holder):
    shell = _CORE_CAPTURES.get(key, {}).get("shell")
    if shell is not None:
        shell.doCleanups()
    for path in holder.values():
        remove_git_dir(path)


def s_native_build(base, correct):
    """Fixture builder for the Node guard tests: genuine S drive with the real guard, captured at armed points.

    The main session file `base/main.jsonl` is pinned (path digest) before the workflow is armed. Each capture is
    copied under `base`; its manifest carries the fixture facts the Node test needs (never state authority).
    """
    base = Path(base)
    main = base / "main.jsonl"
    main.write_text("{}\n", encoding="utf-8")
    # A ":recovery" suffix enrolls keyless local recovery authority before arming, so boundaries pin owner_epoch.
    correct, recovery, _ = correct.partition(":recovery")
    with s_writer_enabled():
        captures = core_lifecycle_captures(s_limits={}, s_correct={"pre": True}.get(correct, correct), s_session=str(main),
                                           s_guard=True, s_recovery=bool(recovery))
        built = {}
        for name, source in captures.items():
            target = base / name
            shutil.copytree(source, target)
            built[name] = {"root": str(target), **S_NATIVE_MANIFEST.get(name, {})}
    print(json.dumps({"main": str(main), "workflow": WORKFLOW_ID, "captures": built}))


def s_native_settle(root, child_session, successor_file=None):
    """Real resolve and commit of the correction whose child the guard completed (settlement charged once)."""
    from capture_context_observation import capture as capture_observation
    import knowledge_return_correction as correction
    root = Path(root)
    state_ref = f".agents/orchestration/runtime/{WORKFLOW_ID}.json"
    folder = f".agents/orchestration/runtime/{WORKFLOW_ID}-evidence/"

    def save(name, value):
        raw = canonical_bytes(value)
        (root / (folder + name)).write_bytes(raw)
        return {"ref": folder + name, "sha256": sha256(raw)}

    with s_writer_enabled():
        state = json.loads((root / state_ref).read_text(encoding="utf-8"))
        k = state["execution"]["project_knowledge"]
        boundary = correction.pointer(root, WORKFLOW_ID, k["correction_boundary"])
        observed = capture_observation(root, WORKFLOW_ID, k["correction_boundary"], Path(child_session))
        assert observed["verdict"] == "evidenced", observed
        observation = save(boundary["dispatch_id"] + "-context.json", observed)
        successor = {}
        if successor_file:
            from knowledge_artifact_history import retain_bytes
            successor = {"successor": retain_bytes(root, WORKFLOW_ID, Path(successor_file).read_bytes())}
        resolution = correction.resolve(root, state, {"context_observation": observation, **successor})["resolution"]
        resolution_ref = save(boundary["dispatch_id"] + "-resolution.json", resolution)
        request = {"context_observation": observation, "resolution": resolution_ref, **successor}
        committed = publish_update(root, state_ref, sha256((root / state_ref).read_bytes()), "correction-commit", request)
        settled = (root / state_ref).read_bytes()
        replay = publish_update(root, state_ref, sha256(settled), "correction-commit", request)
        from knowledge_retry_policy import verified_state_view
        view = verified_state_view(root, json.loads(settled.decode("utf-8")))
        spend = view["correction"]["slot_spend"].get(boundary["slot_id"], {}).get("corrections", 0)
    print(json.dumps({"outcome": resolution["outcome"], "committed": committed["outcome"], "replay": replay["outcome"],
                      "replay_stable": (root / state_ref).read_bytes() == settled, "slot_corrections": spend,
                      "resolution": resolution_ref}))


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "s-native-build":
        s_native_build(sys.argv[2], sys.argv[3])
    elif len(sys.argv) > 1 and sys.argv[1] == "s-native-settle":
        s_native_settle(sys.argv[2], sys.argv[3], *sys.argv[4:5])
    else:
        unittest.main()
