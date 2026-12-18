"""Local operator-cooperative owner recovery (spec-first PRE baseline). Fixture runs, not installed OMP.

The approved module `knowledge_operator_recovery` does not exist yet: it is resolved lazily inside each
behaviour test so that collection of every other test in this file is unaffected. A missing approved surface
is reported as a failure whose message starts with `planned_missing_contract` (readiness, not red evidence).
"""
import argparse
import hashlib
import importlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
import unittest
from contextlib import redirect_stdout
from pathlib import Path

from test_check_knowledge_targets import Workspace, REPO_ROOT, sha256
from test_check_result_contract import DATA_REL, GATE

SCRIPTS = REPO_ROOT / ".agents/scripts"
sys.path.insert(0, str(SCRIPTS))
from check_knowledge_targets import CheckError, status_preview
from knowledge_bootstrap import canonical_bytes, fragment
from knowledge_activation import publish_update
from knowledge_lifecycle import BINDING, current_binding

RUNTIME = ".agents/orchestration/runtime/"
LOCAL = "local_operator_cooperative"
LIMIT = ("Local cooperative trust does not protect against an agent or process with the same OS rights "
         "deliberately forging assertions or bypassing guards.")
SURFACE = ("knowledge_operator_recovery module / main(argv, *, console) / "
           ".agents/scripts/knowledge_operator_recovery.py")


def operator_module(case):
    """Lazy resolution of the approved operator CLI. Only the exact missing surface is readiness."""
    path = SCRIPTS / "knowledge_operator_recovery.py"
    if not path.exists():
        case.fail("planned_missing_contract: approved surface does not exist yet: " + SURFACE)
    module = importlib.import_module("knowledge_operator_recovery")
    if not callable(getattr(module, "main", None)):
        case.fail("planned_missing_contract: approved entry point main(argv, *, console) is missing in " + SURFACE)
    return module


class ScriptedConsole:
    """In-process console seam. Answers are derived from the prompts the command prints."""

    def __init__(self, workflow, *, wrong_token=False, skip_stopped=False, before_commit=None):
        self.workflow = workflow
        self.lines = []
        self.tail = ""
        self.wrong_token = wrong_token
        self.skip_stopped = skip_stopped
        self.before_commit = before_commit
        self.token_reads = 0

    def _emit(self, text=""):
        self.tail = str(text)
        self.lines.append(self.tail)

    write_line = print = write = writeln = output = _emit

    def read_line(self, prompt=""):
        text = str(prompt) + "\n" + self.tail
        token = re.findall(re.escape(self.workflow) + r" ([0-9a-f]{12})", "\n".join(self.lines + [str(prompt)]))
        if re.search(re.escape(self.workflow) + r" [0-9a-f]{12}", text):
            self.token_reads += 1
            if self.before_commit and self.token_reads == 2:
                self.before_commit()
            if self.wrong_token and self.token_reads == 1:
                return self.workflow + " " + "0" * 12
            return self.workflow + " " + token[-1]
        if "NO-RESTART" in text:
            return "NO-RESTART"
        if "STOPPED" in text:
            return "" if self.skip_stopped else "STOPPED"
        if "reason" in text.lower():
            return "fixture reason"
        if "declared_by" in text or "declared by" in text.lower():
            return "fixture-operator"
        return ""

    input = readline = prompt = read_line

    @property
    def text(self):
        return "\n".join(self.lines)


def session_digest(path):
    return hashlib.sha256(os.path.realpath(path).encode()).hexdigest()


class BoundWorkflow:
    """Minimal bound keyless workflow: real Git workspace, checked policy, binding, empty history."""

    def __init__(self, case, *, history=False):
        self.case = case
        self.ws = Workspace(case, index=False)
        self.root = self.ws.root
        with (self.root / ".git/info/exclude").open("a", encoding="utf-8") as handle:
            handle.write("\n.agents/orchestration/runtime/\n")
        self.workflow = "wf-demo-1"
        self.folder = f"{RUNTIME}{self.workflow}-evidence/"
        self.state_ref = f"{RUNTIME}{self.workflow}.json"
        shutil.copytree(REPO_ROOT / DATA_REL, self.root / DATA_REL, dirs_exist_ok=True)
        (self.root / GATE).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(REPO_ROOT / GATE, self.root / GATE)
        self.ws.write(".agents/project-knowledge.json", '{"mode":"disabled"}')
        status = {}
        status_preview(self.root, argparse.Namespace(policy_snapshot=None), status)
        policy = self.save(self.folder + "knowledge-policy.json", status["policy_snapshot"])
        self.old_session = self.root / "old-main.jsonl"
        self.new_session = self.root / "new-main.jsonl"
        for path in (self.old_session, self.new_session):
            path.write_text("{}\n")
        self.old_owner, self.new_owner = session_digest(self.old_session), session_digest(self.new_session)
        self.state = {"workflow_id": self.workflow, "workflow_name": "wf_quick_update", "workflow_definition_version": 6,
                      "current_state": "QUICK_ANALYSIS", "active_agent": "req_analyzer", "status": "running",
                      "history": [{"sequence": 1}] if history else [],
                      "metadata": {"raw_context": {"agent_outputs": []}},
                      "execution": {"project_knowledge": fragment(policy)}}
        self.save(self.state_ref, self.state)
        self.bind()

    def save(self, ref, value):
        raw = canonical_bytes(value)
        self.ws.write(ref, raw.decode("utf-8"))
        return {"ref": ref, "sha256": sha256(raw)}

    def bind(self, pin=None):
        value = {"contract": "knowledge-core-session-binding/v1", "workflow_id": self.workflow,
                 "state_ref": self.state_ref, "workspace": str(self.root.resolve()), "session_sha256": self.old_owner}
        if pin:
            value["recovery_public_key_sha256"] = pin
        return self.save(BINDING, value)

    def raw(self, ref):
        return (self.root / ref).read_bytes()

    def state_bytes(self):
        return self.raw(self.state_ref)

    def load(self):
        return json.loads(self.state_bytes())

    def trust_choice(self, mode=LOCAL, limit=LIMIT, name="trust-choice.json"):
        return self.save(self.folder + name, {"answer": {"recovery_mode": mode}, "accepted_assurance_limit": limit})

    def evidence_names(self):
        return sorted(p.name for p in (self.root / self.folder).glob("*"))

    def operator_records(self):
        return [n for n in self.evidence_names() if n.startswith("core-operator-")]

    def api(self, operation, request):
        ref = self.save(self.folder + f"request-{operation}-{len(self.evidence_names())}.json", request)
        proc = subprocess.run([sys.executable, str(SCRIPTS / "knowledge_runtime.py"), "--root", str(self.root),
            "--state", self.state_ref, "--phase", "activation-publish", "--publish-operation", operation,
            "--expected-state-sha256", sha256(self.state_bytes()), "--core-request", ref["ref"]],
            capture_output=True, text=True, encoding="utf-8")
        return proc.returncode, proc.stdout + proc.stderr

    def enroll_local(self, request=None):
        request = request or {"mode": LOCAL, "trust_choice": self.trust_choice()}
        rc, output = self.api("enroll-recovery-authority", request)
        return rc, output

    def must_enroll_local(self):
        rc, output = self.enroll_local()
        self.case.assertEqual(rc, 0, "fresh keyless local enrollment must succeed: " + output[-600:])
        return self.load()["execution"]["project_knowledge"]

    def operator_run(self, *argv, console):
        module = operator_module(self.case)
        buf = io.StringIO()
        with redirect_stdout(buf):
            rc = module.main(list(argv), console=console)
        return rc, buf.getvalue() + "\n" + console.text

    def recover(self, console, new_owner=None):
        return self.operator_run("recover", "--root", str(self.root), "--workflow", self.workflow,
                                 "--new-owner", new_owner or self.new_owner, console=console)


class LocalEnrollmentTests(unittest.TestCase):
    """PRE-O-003 (REQ-004, VP-003) and the API half of PRE-O-004 (REQ-005, VP-004)."""

    def test_fresh_keyless_enrollment_pins_local_authority_with_trust_choice(self):
        w = BoundWorkflow(self)
        choice = w.trust_choice()
        rc, output = w.enroll_local({"mode": LOCAL, "trust_choice": choice})
        self.assertEqual(rc, 0, "local enrollment with trust_choice must be accepted: " + output[-600:])
        k = w.load()["execution"]["project_knowledge"]
        authority = json.loads(w.raw(k["recovery_authority"]["ref"]))
        binding_sha = sha256(w.raw(BINDING))
        self.assertEqual(authority["contract"], "knowledge-core-recovery-authority/local-operator-v1")
        self.assertEqual(authority["initial_owner"], w.old_owner)
        self.assertEqual(authority["binding_sha256"], binding_sha)
        self.assertEqual(authority["mode"], LOCAL)
        self.assertEqual(authority["trust_choice"], choice)
        self.assertTrue((w.root / f"{w.folder}core-owner-binding-{binding_sha}.bin").is_file())

    def refused(self, w, request, label):
        before = w.state_bytes()
        rc, output = w.enroll_local(request)
        self.assertNotEqual(rc, 0, label + " must be refused: " + output[-300:])
        self.assertEqual(w.state_bytes(), before, label + " must leave state bytes unchanged")

    def test_local_enrollment_refusals_keep_state_unchanged(self):
        w = BoundWorkflow(self)
        good = w.trust_choice()
        self.refused(w, {"mode": LOCAL}, "missing trust_choice")
        self.refused(w, {"mode": LOCAL, "trust_choice": {**good, "sha256": "0" * 64}}, "mismatched trust_choice digest")
        self.refused(w, {"mode": LOCAL, "trust_choice": w.trust_choice(mode="signed", name="other-mode.json")},
                     "trust_choice with different recovery_mode")
        self.refused(w, {"mode": LOCAL, "trust_choice": w.trust_choice(limit=" ", name="blank-limit.json")},
                     "blank accepted_assurance_limit")
        self.refused(w, {"mode": LOCAL, "trust_choice": good, "public_key": "AAAA"}, "mixed key and mode")
        self.refused(w, {"public_key": "AAAA"}, "public key on a keyless binding")
        w.bind(pin="a" * 64)
        self.refused(w, {"mode": LOCAL, "trust_choice": good}, "local enrollment on a key-pinned binding")

    def test_local_enrollment_refused_for_late_or_repeated_instances(self):
        late = BoundWorkflow(self, history=True)
        self.refused(late, {"mode": LOCAL, "trust_choice": late.trust_choice()}, "enrollment with history present")
        outputs = BoundWorkflow(self)
        state = outputs.load()
        state["metadata"]["raw_context"]["agent_outputs"] = [{"dispatch_id": "x"}]
        outputs.save(outputs.state_ref, state)
        self.refused(outputs, {"mode": LOCAL, "trust_choice": outputs.trust_choice()}, "nonempty agent_outputs")
        repeated = BoundWorkflow(self)
        repeated.must_enroll_local()
        self.refused(repeated, {"mode": LOCAL, "trust_choice": repeated.trust_choice(name="again.json")},
                     "repeated enrollment")

    def test_ordinary_recover_owner_api_cannot_commit_local_recovery(self):
        from knowledge_request_validation import validate_request
        w = BoundWorkflow(self)
        w.must_enroll_local()
        declaration = w.save(w.folder + "handwritten-declaration.json",
                             {"contract": "knowledge-core-operator-retirement/v1", "workflow_id": w.workflow})
        commit = w.save(w.folder + "handwritten-commit.json",
                        {"contract": "knowledge-core-operator-commit/v1", "workflow_id": w.workflow,
                         "declaration": declaration})
        state, binding = w.state_bytes(), w.raw(BINDING)
        for pointer in (declaration, commit):
            for extra in ({}, {"confirm": True, "approval": "exec"}):
                rc, output = w.api("recover-owner", {"retirement": pointer, **extra})
                self.assertNotEqual(rc, 0, "agent API must refuse local recovery: " + output[-300:])
                self.assertEqual(w.state_bytes(), state)
                self.assertEqual(w.raw(BINDING), binding)
                self.assertEqual(w.operator_records(), [])
        with self.assertRaises(CheckError):
            validate_request("recover-owner", {"retirement": commit, "confirm": True, "approval": "exec"})


class OperatorConsoleTests(unittest.TestCase):
    """PRE-O-017 (REQ-005, VP-004 console portion) and PRE-O-016 (REQ-003, VP-002 status/recover)."""

    def test_no_console_device_exits_2_without_records(self):
        script = SCRIPTS / "knowledge_operator_recovery.py"
        if not script.exists():
            self.fail("planned_missing_contract: approved surface does not exist yet: " + SURFACE)
        w = BoundWorkflow(self)
        w.must_enroll_local()
        state, binding = w.state_bytes(), w.raw(BINDING)
        flags = 0
        if os.name == "nt":
            flags = subprocess.CREATE_NO_WINDOW | subprocess.DETACHED_PROCESS
        proc = subprocess.run([sys.executable, str(script), "recover", "--root", str(w.root), "--workflow", w.workflow,
            "--new-owner", w.new_owner], input="STOPPED\nNO-RESTART\n", capture_output=True, text=True,
            creationflags=flags, **({} if os.name == "nt" else {"start_new_session": True}))
        self.assertEqual(proc.returncode, 2, proc.stdout + proc.stderr)
        self.assertRegex(proc.stdout + proc.stderr, r"(?i)console")
        self.assertEqual(w.operator_records(), [])
        self.assertEqual((w.state_bytes(), w.raw(BINDING)), (state, binding))

    def test_wrong_or_missing_typed_confirmation_exits_1_without_records(self):
        operator_module(self)
        w = BoundWorkflow(self)
        w.must_enroll_local()
        state = w.state_bytes()
        for label, console in (("wrong digest prefix", ScriptedConsole(w.workflow, wrong_token=True)),
                               ("missing STOPPED", ScriptedConsole(w.workflow, skip_stopped=True))):
            rc, output = w.recover(console)
            self.assertEqual(rc, 1, label + ": " + output[-400:])
            self.assertEqual(w.operator_records(), [], label)
            self.assertEqual(w.state_bytes(), state, label)

    def test_unenrolled_status_is_quarantine_and_recover_refuses(self):
        operator_module(self)
        w = BoundWorkflow(self)
        state, binding = w.state_bytes(), w.raw(BINDING)
        console = ScriptedConsole(w.workflow)
        rc, output = w.operator_run("status", "--root", str(w.root), "--workflow", w.workflow, console=console)
        self.assertEqual(rc, 0, output)
        self.assertEqual(json.loads(output[:output.rindex("}") + 1])["classification"], "not_enrolled_quarantine")
        rc, output = w.recover(ScriptedConsole(w.workflow))
        self.assertEqual(rc, 1, output)
        self.assertEqual(w.operator_records(), [])
        self.assertEqual((w.state_bytes(), w.raw(BINDING)), (state, binding))


def registered_bind(case, w, *, answer=True, session=None, has_ui=True, kind="main", mutation=None, aborted=False, after_cas=None):
    """Exercise the registered host tool, not a console or a handwritten recovery request."""
    script = """
import fs from 'node:fs';
import path from 'node:path';
import cp from 'node:child_process';
import {syncBuiltinESMExports} from 'node:module';
import {fileURLToPath} from 'node:url';
const [extension,root,workflow,session,optionsJSON]=process.argv.slice(2);
const options=JSON.parse(optionsJSON), tools=[];
const scripts=fileURLToPath(new URL('../../.agents/scripts/',extension));
const spawn=cp.spawnSync;
// Route the real Python publisher to this checkout, without adding scripts to the observed fixture tree.
cp.spawnSync=(command,args,opts={})=>{
  if(/^python(?:3)?(?:\\.exe)?$/.test(command)) {
    args=['-B',...args.map(arg=>typeof arg==='string'&&arg.startsWith('.agents/scripts/')
      ?path.join(scripts,arg.slice('.agents/scripts/'.length)):arg)];
    opts={...opts,env:{...process.env,...opts.env,PYTHONPATH:scripts}};
    if(options.after_cas && args.includes('-c')) {
      const fault="import os,json;from pathlib import Path;import knowledge_owner_recovery as recovery\\ndef crash_after_cas(root,state,k,record):\\n if "+JSON.stringify(options.after_cas)+"=='replace':\\n  marker=next(m for m in record['markers'] if m['ref'].endswith('core-parent-live.json'))\\n  (root/marker['ref']).write_bytes(b'foreign replacement after CAS')\\n os._exit(79)\\nrecovery.cleanup=crash_after_cas\\n";
      const code=args.indexOf('-c');
      args[code+1]=fault+args[code+1];
    }
    if(options.s_writer) {
      const code=args.indexOf('-c'),script=args.findIndex(arg=>arg.endsWith('.py'));
      if(code!==-1) {
        args[code+1]='import workflow_definition;workflow_definition.S_PROFILE_WRITER_ENABLED=True;'+args[code+1];
      } else if(script!==-1) {
        args=['-B','-c',"import runpy,sys;import workflow_definition;workflow_definition.S_PROFILE_WRITER_ENABLED=True;script=sys.argv.pop(1);runpy.run_path(script,run_name='__main__')",...args.slice(script)];
      }
    }
  }
  return spawn(command,args,opts);
};
syncBuiltinESMExports();
const {default:gate}=await import(extension);
gate({zod:{object:shape=>({shape}),string:()=>({regex:pattern=>({pattern})})},
  on:()=>{},events:{on:()=>{}},registerTool:tool=>tools.push(tool)});
const prompts=[],signal={aborted:options.aborted};
const ctx={cwd:root,agent:{kind:options.kind},hasUI:options.hasUI,
  sessionManager:{getSessionFile:()=>session},
  ui:{confirm:async (...args)=>{
    prompts.push(args);
    if(options.mutation) {
      const target=path.join(root,options.mutation.ref);
      fs.writeFileSync(target,options.mutation.raw);
    }
    if(options.answer==='abort') signal.aborted=true;
    return options.answer==='abort' ? true : options.answer;
  }}};
const result=await tools.find(t=>t.name==='knowledge_core_bind')
  .execute('takeover-call',{workflow_id:workflow},signal,()=>{},ctx);
console.log(JSON.stringify({result,prompts}));
"""
    proc = subprocess.run(["node", "--input-type=module", "-", (REPO_ROOT / ".omp/extensions/advisor-reconciliation-gate.mjs").as_uri(),
        str(w.root), w.workflow, str(session or w.new_session),
        json.dumps({"answer": answer, "hasUI": has_ui, "kind": kind, "mutation": mutation, "aborted": aborted,
                    "s_writer": importlib.import_module("workflow_definition").S_PROFILE_WRITER_ENABLED,
                    "after_cas": after_cas})],
        input=script, text=True, capture_output=True, encoding="utf-8", timeout=30)
    case.assertEqual(proc.returncode, 0, proc.stderr)
    return json.loads(proc.stdout.strip().splitlines()[-1])


def reopened_mutation(case, w, source):
    script = """
import {pathToFileURL} from 'node:url';
const [module,root,session,source]=process.argv.slice(2);
const {createCoreTaskGuard}=await import(pathToFileURL(module).href);
const ctx={cwd:root,agent:{kind:'main'},sessionManager:{getSessionFile:()=>session}};
const guard=createCoreTaskGuard();
let attachError=null;
try {guard.attach(ctx);} catch(error) {attachError=error.message;}
const verdict=guard.guardWrite({toolName:'edit',input:{path:source}},ctx);
console.log(JSON.stringify({verdict:verdict??null,attachError}));
"""
    proc = subprocess.run(["node", "--input-type=module", "-",
        str(REPO_ROOT / ".agents/scripts/knowledge-core-task-guard.mjs"), str(w.root),
        str(w.new_session), source], input=script, text=True, capture_output=True, encoding="utf-8", timeout=30)
    case.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
    return json.loads(proc.stdout.strip().splitlines()[-1])


def checkout_inventory(root):
    return {p.relative_to(root).as_posix(): p.read_bytes()
            for p in root.rglob("*") if p.is_file() and ".git" not in p.relative_to(root).parts}


class BindTakeoverTests(unittest.TestCase):
    def test_bind_takeover_late_pin_preserves_binding_and_replays_effective_owner(self):
        w = BoundWorkflow(self)
        binding, history = w.raw(BINDING), w.load()["history"]
        result = registered_bind(self, w)
        self.assertFalse(result["result"].get("isError"), result)
        self.assertEqual(len(result["prompts"]), 1)
        prompt = " ".join(map(str, result["prompts"][0]))
        self.assertIn(w.workflow, prompt)
        self.assertRegex(prompt, "(?i)old session.*children.*stopped")
        self.assertRegex(prompt, "(?i)partial.*kept")
        state = w.load()
        k = state["execution"]["project_knowledge"]
        self.assertEqual(w.raw(BINDING), binding)
        self.assertEqual(state["history"], history)
        self.assertEqual(len(k["owner_transfers"]), 1)
        self.assertIn("recovery_authority", k)
        self.assertEqual(current_binding(w.root, w.workflow)["session_sha256"], w.new_owner)
        again = registered_bind(self, w)
        self.assertFalse(again["result"].get("isError"), again)
        self.assertEqual(again["prompts"], [])
        self.assertEqual(len(w.load()["execution"]["project_knowledge"]["owner_transfers"]), 1)
        retired = registered_bind(self, w, session=w.old_session, answer=False)
        self.assertTrue(retired["result"].get("isError"), retired)
        self.assertEqual(current_binding(w.root, w.workflow)["session_sha256"], w.new_owner)

    def test_bind_takeover_retired_owner_refuses_before_confirmation(self):
        w = BoundWorkflow(self)
        self.assertFalse(registered_bind(self, w)["result"].get("isError"))
        before = checkout_inventory(w.root)
        retired = registered_bind(self, w, session=w.old_session, answer=True)
        self.assertTrue(retired["result"].get("isError"), retired)
        self.assertEqual(retired["prompts"], [])
        self.assertEqual(checkout_inventory(w.root), before)
        self.assertEqual(current_binding(w.root, w.workflow)["session_sha256"], w.new_owner)

    def test_bind_takeover_detached_unselected_transfer_blocks_second_workflow_until_rebind(self):
        from types import SimpleNamespace
        w = BoundWorkflow(self)
        def workflow(name, owner):
            policy = w.save(RUNTIME + name + "-evidence/knowledge-policy.json",
                            json.loads(w.raw(w.load()["execution"]["project_knowledge"]["policy"]["ref"])))
            state = {**w.load(), "workflow_id": name,
                     "execution": {"project_knowledge": fragment(policy)}}
            w.save(RUNTIME + name + ".json", state)
            w.save(RUNTIME + name + "-evidence/core-session-binding.json", {
                "contract": "knowledge-core-session-binding/v1", "workflow_id": name,
                "state_ref": RUNTIME + name + ".json", "workspace": str(w.root.resolve()),
                "session_sha256": owner})
        detached, second = "detached-before-takeover", "second-takeover"
        workflow(detached, w.new_owner)
        second_owner = w.root / "second-original-main.jsonl"
        second_owner.write_bytes(b"{}\n")
        workflow(second, session_digest(second_owner))
        script = """
import {pathToFileURL} from 'node:url';
const [scripts,root,session,workflow]=process.argv.slice(2);
const {createCoreTaskGuard}=await import(pathToFileURL(scripts+'/knowledge-core-task-guard.mjs').href);
const {publishSelection}=await import(pathToFileURL(scripts+'/advisor-session.mjs').href);
const ctx={cwd:root,agent:{kind:'main'},sessionManager:{getSessionFile:()=>session}};
const proof=createCoreTaskGuard().detachProof(workflow,ctx);
console.log(JSON.stringify(publishSelection(root,session,workflow,'detach',[proof],null)));
"""
        detached_result = subprocess.run(["node", "--input-type=module", "-", str(SCRIPTS),
            str(w.root), str(w.new_session), detached], input=script, capture_output=True,
            text=True, encoding="utf-8", timeout=30)
        self.assertEqual(detached_result.returncode, 0, detached_result.stdout + detached_result.stderr)
        self.assertEqual(json.loads(detached_result.stdout)["action"], "detach")
        crashed = registered_bind(self, w, after_cas="exit")
        self.assertTrue(crashed["result"].get("isError"), crashed)
        self.assertEqual(len(w.load()["execution"]["project_knowledge"]["owner_transfers"]), 1)
        before = checkout_inventory(w.root)
        other = SimpleNamespace(root=w.root, workflow=second, new_session=w.new_session)
        refused = registered_bind(self, other, answer=True)
        self.assertTrue(refused["result"].get("isError"), refused)
        self.assertRegex(refused["result"]["content"][0]["text"],
                         "committed takeover requires cleanup and explicit rebind")
        self.assertEqual(checkout_inventory(w.root), before)
        rebound = registered_bind(self, w)
        self.assertFalse(rebound["result"].get("isError"), rebound)
        self.assertEqual(rebound["prompts"], [])
        self.assertEqual(len(w.load()["execution"]["project_knowledge"]["owner_transfers"]), 1)
        self.assertEqual(current_binding(w.root, w.workflow)["session_sha256"], w.new_owner)

    def test_bind_takeover_recovers_retained_return_and_index_publisher_locks(self):
        from runtime_state_publication import publication_guard, LOCK_CONTRACT
        for operation in ("reject-return", "index-result"):
            with self.subTest(operation=operation):
                w = BoundWorkflow(self)
                target = w.root / w.state_ref
                lock = target.with_name(w.workflow + "-core-update.lock")
                with publication_guard(target) as token:
                    lock.write_bytes(canonical_bytes({"contract": LOCK_CONTRACT, "state_name": target.name,
                        "expected_state_sha256": sha256(w.state_bytes()), "operation": operation,
                        "boundary": None, "guard_token": token, "token": "b"*32}))
                result = registered_bind(self, w)
                self.assertFalse(result["result"].get("isError"), result)
                self.assertEqual(len(result["prompts"]), 1)
                self.assertFalse(lock.exists())
                self.assertEqual(current_binding(w.root, w.workflow)["session_sha256"], w.new_owner)

    def test_bind_takeover_refusals_leave_exact_inventory_unchanged(self):
        for label, options in (
                ("decline", {"answer": False}), ("dismiss", {"answer": None}),
                ("abort during prompt", {"answer": "abort"}), ("already aborted", {"aborted": True}),
                ("missing UI", {"has_ui": False}), ("subagent", {"kind": "sub"})):
            with self.subTest(label=label):
                w = BoundWorkflow(self)
                shutil.copytree(SCRIPTS, w.root / ".agents/scripts", ignore=shutil.ignore_patterns("__pycache__"))
                before = checkout_inventory(w.root)
                result = registered_bind(self, w, **options)
                self.assertTrue(result["result"].get("isError"), result)
                self.assertEqual(checkout_inventory(w.root), before)
                self.assertEqual(len(result["prompts"]), 1 if label in ("decline", "dismiss", "abort during prompt") else 0)

    def test_bind_takeover_recovers_both_attributable_lock_names(self):
        from runtime_state_publication import publication_guard, LOCK_CONTRACT
        w = BoundWorkflow(self)
        state_path = w.root / w.state_ref
        locks = []
        with publication_guard(state_path) as token:
            for suffix, operation in (("-core-update.lock", "arm"), ("-bootstrap.lock", "bootstrap-publish")):
                target = state_path.with_name(w.workflow + suffix)
                target.write_bytes(canonical_bytes({"contract": LOCK_CONTRACT, "state_name": state_path.name,
                    "expected_state_sha256": sha256(w.state_bytes()), "operation": operation,
                    "boundary": None, "guard_token": token, "token": "b"*32}))
                locks.append(target)
        foreign = state_path.with_name("other-core-update.lock")
        foreign.write_bytes(b"foreign workflow lock\n")
        result = registered_bind(self, w)
        self.assertFalse(result["result"].get("isError"), result)
        self.assertEqual(len(result["prompts"]), 1)
        for target in locks:
            self.assertFalse(target.exists(), target.name)
        self.assertEqual(foreign.read_bytes(), b"foreign workflow lock\n")
        self.assertEqual(current_binding(w.root, w.workflow)["session_sha256"], w.new_owner)

    def test_bind_takeover_held_guard_refuses_without_touching_controls(self):
        from runtime_state_publication import publication_guard
        w = BoundWorkflow(self)
        shutil.copytree(SCRIPTS, w.root / ".agents/scripts", ignore=shutil.ignore_patterns("__pycache__"))
        with publication_guard(w.root / w.state_ref):
            pass
        before = checkout_inventory(w.root)
        with publication_guard(w.root / w.state_ref):
            result = registered_bind(self, w)
            self.assertTrue(result["result"].get("isError"), result)
        self.assertEqual(checkout_inventory(w.root), before)
        self.assertEqual(current_binding(w.root, w.workflow)["session_sha256"], w.old_owner)

    def test_bind_takeover_replaced_lock_during_confirmation_is_retained(self):
        from runtime_state_publication import publication_guard, LOCK_CONTRACT
        w = BoundWorkflow(self)
        target = w.root / f"{RUNTIME}{w.workflow}-bootstrap.lock"
        with publication_guard(w.root / w.state_ref) as token:
            target.write_bytes(canonical_bytes({"contract": LOCK_CONTRACT, "state_name": w.workflow + ".json",
                "expected_state_sha256": sha256(w.state_bytes()), "operation": "bootstrap-publish",
                "boundary": None, "guard_token": token, "token": "b"*32}))
        state = w.state_bytes()
        result = registered_bind(self, w, mutation={"ref": target.relative_to(w.root).as_posix(), "raw": "replacement"})
        self.assertEqual(len(result["prompts"]), 1)
        self.assertTrue(result["result"].get("isError"), result)
        self.assertEqual(target.read_bytes(), b"replacement")
        self.assertEqual(w.state_bytes(), state)
        self.assertEqual(current_binding(w.root, w.workflow)["session_sha256"], w.old_owner)

    def test_bind_takeover_foreign_or_wrong_guard_lock_never_deletes_either_name(self):
        from runtime_state_publication import publication_guard, LOCK_CONTRACT
        for field, value in (("state_name", "foreign.json"), ("guard_token", "0"*32),
                             ("operation", "not-bootstrap")):
            with self.subTest(field=field):
                w = BoundWorkflow(self)
                shutil.copytree(SCRIPTS, w.root / ".agents/scripts", ignore=shutil.ignore_patterns("__pycache__"))
                with publication_guard(w.root / w.state_ref) as token:
                    for suffix, operation in (("-core-update.lock", "arm"), ("-bootstrap.lock", "bootstrap-publish")):
                        record = {"contract": LOCK_CONTRACT, "state_name": w.workflow + ".json",
                            "expected_state_sha256": sha256(w.state_bytes()), "operation": operation,
                            "boundary": None, "guard_token": token, "token": "b"*32}
                        if suffix == "-bootstrap.lock":
                            record[field] = value
                        (w.root / f"{RUNTIME}{w.workflow}{suffix}").write_bytes(canonical_bytes(record))
                before = checkout_inventory(w.root)
                result = registered_bind(self, w)
                self.assertTrue(result["result"].get("isError"), result)
                self.assertEqual(checkout_inventory(w.root), before)

    def test_bind_takeover_malformed_lock_is_not_deleted(self):
        w = BoundWorkflow(self)
        target = w.root / f"{RUNTIME}{w.workflow}-bootstrap.lock"
        target.write_bytes(b"{")
        shutil.copytree(SCRIPTS, w.root / ".agents/scripts", ignore=shutil.ignore_patterns("__pycache__"))
        before = checkout_inventory(w.root)
        result = registered_bind(self, w)
        self.assertTrue(result["result"].get("isError"), result)
        self.assertEqual(checkout_inventory(w.root), before)


class IdleTransferTests(unittest.TestCase):
    """PRE-O-006 (REQ-005, REQ-006, VP-005)."""

    def test_idle_recovery_commits_one_cas_with_audit_records_and_epoch(self):
        operator_module(self)
        w = BoundWorkflow(self)
        w.must_enroll_local()
        history = w.load()["history"]
        rc, output = w.recover(ScriptedConsole(w.workflow))
        self.assertEqual(rc, 0, output[-600:])
        state = w.load()
        k = state["execution"]["project_knowledge"]
        self.assertEqual(len(k["owner_transfers"]), 1)
        self.assertEqual(state["history"], history)
        commit = json.loads(w.raw(k["owner_transfers"][0]["ref"]))
        self.assertEqual(commit["contract"], "knowledge-core-operator-commit/v1")
        declaration = json.loads(w.raw(commit["declaration"]["ref"]))
        self.assertEqual(sha256(w.raw(commit["declaration"]["ref"])), commit["declaration"]["sha256"])
        self.assertEqual(declaration["contract"], "knowledge-core-operator-retirement/v1")
        self.assertEqual(declaration["assurance"], LOCAL)
        self.assertIs(declaration["independently_attested"], False)
        self.assertIs(declaration["all_execution_stopped"], True)
        self.assertIs(declaration["restart_prevented"], True)
        self.assertEqual(declaration["reason"], "fixture reason")
        for field in ("declared_by", "os_user", "host", "pid"):
            self.assertIn(field, declaration["operator"])
        self.assertTrue(declaration["transcript"])
        self.assertTrue((w.root / (w.folder + "core-owner-state-" + declaration["state_sha256"] + ".bin")).is_file())
        self.assertEqual(current_binding(w.root, w.workflow)["session_sha256"], w.new_owner)

    def test_pre_cas_failure_leaves_reported_orphans_and_original_owner(self):
        operator_module(self)
        w = BoundWorkflow(self)
        w.must_enroll_local()

        def ordinary_publish():
            state = w.load()
            state["metadata"]["additional"] = "ordinary publish between confirmation and CAS"
            w.save(w.state_ref, state)

        rc, output = w.recover(ScriptedConsole(w.workflow, before_commit=ordinary_publish))
        self.assertEqual(rc, 1, output[-600:])
        orphans = w.operator_records()
        self.assertTrue(orphans)
        for name in orphans:
            self.assertIn(name, output, "surviving process must report the orphan record paths")
        self.assertEqual(w.load()["metadata"]["additional"], "ordinary publish between confirmation and CAS")
        self.assertNotIn("owner_transfers", w.load()["execution"]["project_knowledge"])
        self.assertEqual(current_binding(w.root, w.workflow)["session_sha256"], w.old_owner)

    def test_verified_owner_status_and_retirement_reconciliation(self):
        import knowledge_owner_recovery as recovery
        w = BoundWorkflow(self)
        before = w.state_bytes()
        status = recovery.owner_status(w.root, w.load())
        self.assertEqual(status["mode"], "not_enrolled")
        self.assertFalse(status["local_recovery_available"])
        self.assertEqual(w.state_bytes(), before)
        w.must_enroll_local()
        initial = recovery.owner_status(w.root, w.load())
        self.assertEqual(initial["mode"], LOCAL)
        self.assertEqual(initial["owner_epoch"], 0)
        self.assertTrue(initial["local_recovery_available"])
        self.assertFalse(initial["external_recovery_available"])
        rc, output = w.recover(ScriptedConsole(w.workflow))
        self.assertEqual(rc, 0, output)
        state = w.load()
        status = recovery.owner_status(w.root, state)
        ref = state["execution"]["project_knowledge"]["owner_transfers"][0]
        self.assertEqual(status["binding_owner"], w.new_owner)
        self.assertEqual(status["owner_epoch"], 1)
        self.assertEqual(status["retired_owners"], [w.old_owner])
        result = recovery.reconcile_retirement(w.root, state, ref)
        self.assertEqual(result["publication_status"], "committed")
        self.assertTrue(result["cleanup_eligible"])
        self.assertFalse(result["retry_safe"])
        orphan = w.save(w.folder + "orphan.json", {"not": "authority"})
        self.assertEqual(recovery.reconcile_retirement(w.root, state, orphan)["publication_status"], "not_published")
        advanced = json.loads(w.state_bytes())
        advanced["history"].append({"sequence": 1})
        self.assertFalse(recovery.reconcile_retirement(w.root, advanced, ref)["cleanup_eligible"])
        # Presence of the exact pointer alone is not proof of valid transfer.
        (w.root / ref["ref"]).write_bytes(b"{}")
        with self.assertRaises(CheckError):
            recovery.reconcile_retirement(w.root, state, ref)

    def test_native_selection_rebuilds_only_for_effective_owner(self):
        w = BoundWorkflow(self)
        w.must_enroll_local()
        rc, output = w.recover(ScriptedConsole(w.workflow))
        self.assertEqual(rc, 0, output)
        before = (w.state_bytes(), w.raw(BINDING))
        probe = w.root / "owner-probe.mjs"
        probe.write_text(
            "import {createCoreTaskGuard} from " + json.dumps((SCRIPTS / "knowledge-core-task-guard.mjs").as_uri()) + ";\n"
            "const [root,workflow,oldFile,newFile]=process.argv.slice(2);\n"
            "const ctx=file=>({cwd:root,agent:{kind:'main'},sessionManager:{getSessionFile:()=>file}});\n"
            "const guard=createCoreTaskGuard(); let retired=false;\n"
            "try { guard.bind(workflow,ctx(oldFile)); } catch(e) { retired=true; }\n"
            "const bound=guard.bind(workflow,ctx(newFile));\n"
            "const repeated=guard.bind(workflow,ctx(newFile));\n"
            "console.log(JSON.stringify({retired,bound,repeated}));\n", encoding="utf-8")
        proc = subprocess.run(["node", str(probe), str(w.root), w.workflow,
                               str(w.old_session), str(w.new_session)], capture_output=True, text=True)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        result = json.loads(proc.stdout)
        self.assertTrue(result["retired"])
        self.assertEqual(result["bound"]["status"], "bound")
        self.assertEqual(result["repeated"]["status"], "already_bound")
        self.assertEqual((w.state_bytes(), w.raw(BINDING)), before)

    def test_orphan_record_files_alone_grant_nothing(self):
        operator_module(self)
        w = BoundWorkflow(self)
        w.must_enroll_local()
        w.save(w.folder + "core-operator-forged-" + "a" * 64 + ".json",
               {"contract": "knowledge-core-operator-commit/v1", "workflow_id": w.workflow})
        self.assertEqual(current_binding(w.root, w.workflow)["session_sha256"], w.old_owner)


class IsolationTests(unittest.TestCase):
    """PRE-O-010 (REQ-007, VP-008): signed-only consumers refuse local authority and operator_cessation."""

    def test_s_infrastructure_verify_refuses_operator_cessation_first(self):
        import knowledge_infrastructure_evidence as b3
        from knowledge_core import MUTATION
        ptr = {"ref": RUNTIME + "wf-demo-1-evidence/x.json", "sha256": "a" * 64}
        k = {"contract_profile": "knowledge-core/flex-v2", "retry_policy": {}}
        boundary = {"contract": MUTATION, "native_owner": "b" * 64, "dispatch_id": "d1"}
        resolution = {"outcome": "interrupted", "return_disposition": "not_delivered", "claim": ptr, "boundary": ptr,
                      "native_lifecycle": {"status": "failed"}, "operator_cessation": ptr, "return": None,
                      "receipt": None, "acceptance": None, "delivery_revision": None, "partial_recovery": None,
                      "external_cessation": None}
        with self.assertRaisesRegex(CheckError,
                "^Infrastructure exemption requires failed native execution without task result or mutation$"):
            b3.verify(Path("."), "wf-demo-1", k, boundary, resolution)

    def local_authority(self, w, *, pin=None):
        binding = w.bind(pin=pin)
        retained = w.save(w.folder + "core-owner-binding-" + binding["sha256"] + ".bin", {})
        authority = w.save(w.folder + "local-authority.json", {
            "contract": "knowledge-core-recovery-authority/local-operator-v1", "workflow_id": w.workflow,
            "initial_owner": w.old_owner, "binding_sha256": binding["sha256"], "mode": LOCAL,
            "trust_choice": w.trust_choice()})
        (w.root / retained["ref"]).write_bytes((w.root / BINDING).read_bytes())
        state = w.load()
        state["execution"]["project_knowledge"]["recovery_authority"] = authority
        w.save(w.state_ref, state)
        return authority


    def test_key_pinned_binding_with_local_authority_is_refused_by_python_reader(self):
        w = BoundWorkflow(self)
        self.local_authority(w, pin="c" * 64)
        with self.assertRaises(CheckError):
            current_binding(w.root, w.workflow)

    def test_local_lineage_with_signed_envelope_is_refused_by_python_reader(self):
        w = BoundWorkflow(self)
        self.local_authority(w)
        state = w.load()
        envelope = w.save(w.folder + "signed-envelope.json", {"statement": "e30=", "signature": "AA=="})
        state["execution"]["project_knowledge"]["owner_transfers"] = [envelope]
        w.save(w.state_ref, state)
        with self.assertRaises(CheckError):
            current_binding(w.root, w.workflow)


class OldReaderCompatibilityTests(unittest.TestCase):
    """PRE-O-011 (REQ-008, VP-009): baseline 0a99a90 readers fail closed on local-enrolled state."""

    BASELINE = "0a99a9030e07185c5054046093cd5ace3df98072"

    def test_baseline_readers_refuse_retired_and_new_owner(self):
        operator_module(self)
        w = BoundWorkflow(self)
        w.must_enroll_local()
        rc, output = w.recover(ScriptedConsole(w.workflow))
        self.assertEqual(rc, 0, output[-600:])
        base = w.root.parent / "baseline"
        base.mkdir()
        archive = subprocess.run(["git", "archive", self.BASELINE, ".agents/scripts"], cwd=REPO_ROOT,
                                 capture_output=True, check=True).stdout
        subprocess.run(["tar", "-x", "-C", str(base)], input=archive, check=True)
        scripts = base / ".agents/scripts"
        probe = (
            "import {createCoreTaskGuard} from process.argv[1];\n"
        )
        script = base / "probe.mjs"
        script.write_text(
            "import {createCoreTaskGuard} from " + json.dumps((scripts / "knowledge-core-task-guard.mjs").as_uri()) + ";\n"
            "const [root,session]=process.argv.slice(2);\n"
            "const ctx={cwd:root,agent:{kind:'main'},sessionManager:{getSessionFile:()=>session}};\n"
            "const event={toolName:'task',toolCallId:'c',input:{agent:'req_analyzer',task:'analysis'}};\n"
            "let out;try{out=createCoreTaskGuard().before(event,ctx,{commit:false})??{block:false};}"
            "catch(e){out={block:true,thrown:String(e.message)};}\n"
            "process.stdout.write(JSON.stringify(out));\n", encoding="utf-8")
        for label, session in (("retired owner", w.old_session), ("new owner", w.new_session)):
            proc = subprocess.run(["node", str(script), str(w.root), str(session)], capture_output=True, text=True)
            self.assertEqual(proc.returncode, 0, proc.stderr)
            self.assertTrue(json.loads(proc.stdout).get("block"), "baseline guard must block the " + label)
        reader = subprocess.run([sys.executable, "-c",
            "import sys;from pathlib import Path;sys.path.insert(0,sys.argv[1]);"
            "from knowledge_lifecycle import current_binding;"
            "r=current_binding(Path(sys.argv[2]),sys.argv[3]);print(r['session_sha256'])",
            str(scripts), str(w.root), w.workflow], capture_output=True, text=True)
        self.assertNotEqual(reader.returncode, 0, "baseline Python reader must raise: " + reader.stdout)
        self.assertNotIn(w.old_owner, reader.stdout)
        self.assertIn("CheckError", reader.stderr)


if __name__ == "__main__":
    unittest.main()
