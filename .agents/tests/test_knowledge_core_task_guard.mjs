import test, { after } from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import crypto from 'node:crypto';
import cp from 'node:child_process';
import { syncBuiltinESMExports } from 'node:module';
import { fileURLToPath } from 'node:url';
import { execFileSync } from 'node:child_process';
import { createCoreTaskGuard, coreNestedReason, reserveCoreWriter, releaseCoreWriter } from '../scripts/knowledge-core-task-guard.mjs';
import { publishSelection, selectionHead, sessionIdentity } from '../scripts/advisor-session.mjs';

const hash = bytes => crypto.createHash('sha256').update(bytes).digest('hex');
const LEGACY_LEASE = '.agents/orchestration/runtime/.knowledge-core-worktree-lease.json';
const LEGACY_BINDING = '.agents/orchestration/runtime/.knowledge-core-session-binding.json';
function gitIgnoreRuntime(f) {
  execFileSync('git',['init','-q'],{cwd:f.root});
  fs.writeFileSync(path.join(f.root,'.git/info/exclude'),'.agents/orchestration/runtime/\n');
}
function fixture(t) {
  const root = fs.mkdtempSync(path.join(os.tmpdir(), 'core-task-'));
  t.after(() => fs.rmSync(root, { recursive: true, force: true }));
  const dir = '.agents/orchestration/runtime/';
  const workflow = 'wf-test';
  const stateRef = dir + workflow + '.json';
  const put = (ref, value) => {
    fs.mkdirSync(path.dirname(path.join(root, ref)), { recursive: true });
    const raw = Buffer.from(JSON.stringify(value));
    fs.writeFileSync(path.join(root, ref), raw);
    return { ref, sha256: hash(raw) };
  };
  const boundary = put(dir + workflow + '-evidence/boundary.json', {
    contract: 'knowledge-core-boundary/v1', workflow_id: workflow, dispatch_id: 'd1',
    role: 'implementer', state: 'IMPLEMENTATION', intent_digest: 'a'.repeat(64),
    allowed_paths:['src/a.py'],baseline:{ref:dir+workflow+'-evidence/baseline.json',sha256:'b'.repeat(64)}
  });
  const policy = put(dir + workflow + '-evidence/knowledge-policy.json', {fixture:true});
  const state = { workflow_id: workflow, workflow_definition_version: 6, workflow_name: 'wf_quick_update',
    status: 'running', current_state: 'IMPLEMENTATION', active_agent: 'implementer',
    execution: { project_knowledge: { mode: 'knowledge-v2', adoption_ref: 'workflow-definition:6/default-knowledge-v2',
      policy, intent: { sha256: 'a'.repeat(64) }, outstanding_boundary: boundary } } };
  const decision=put(dir+workflow+'-evidence/decision.json',{contract:'orchestrator-transition-decision/v1',
    workflow_id:workflow,from_state:'PRE_IMPLEMENT_TESTING',to_state:'IMPLEMENTATION',
    event:'baseline_ready',guard:'fixture-guard'});
  state.history=[{from_state:'PRE_IMPLEMENT_TESTING',to_state:'IMPLEMENTATION',
    event:'baseline_ready',guard:'fixture-guard',ordinary_decision:decision}];
  put(stateRef, state);
  const sessionFile=path.join(root,'main.jsonl');
  fs.writeFileSync(sessionFile,'{}\n');
  const ctx = { cwd: root, agent: { kind: 'main' }, sessionManager: { getSessionFile: () => sessionFile } };
  const bindingRef=dir+workflow+'-evidence/core-session-binding.json';
  const bind=()=>put(bindingRef,{contract:'knowledge-core-session-binding/v1',workflow_id:workflow,
    state_ref:stateRef,workspace:fs.realpathSync(root),session_sha256:hash(Buffer.from(fs.realpathSync.native(sessionFile)))});
  bind();
  const event = { toolName: 'task', toolCallId: 'call-1', input: { tasks: [
    { agent: 'implementer', task: 'Assignment\nKNOWLEDGE_CORE_BOUNDARY d1 ' + boundary.sha256 }
  ] } };
  return { root, state, stateRef, put, ctx, event, boundary, workflow, bindingRef, bind, sessionFile };
}

function occupiedLinkedFixture(t) {
  const f = fixture(t);
  gitIgnoreRuntime(f);
  fs.writeFileSync(path.join(f.root, 'anchor.txt'), 'fixture\n');
  execFileSync('git', ['add', 'anchor.txt'], {cwd:f.root});
  execFileSync('git', ['-c', 'user.name=Fixture', '-c', 'user.email=fixture@example.invalid',
    'commit', '-qm', 'fixture'], {cwd:f.root});
  const linked = path.join(f.root, 'linked');
  execFileSync('git', ['worktree', 'add', '--detach', linked], {cwd:f.root, stdio:'ignore'});
  const runtime = '.agents/orchestration/runtime';
  fs.cpSync(path.join(f.root, runtime), path.join(linked, runtime), {recursive:true});
  const put = (ref, value) => {
    const target = path.join(linked, ref);
    fs.mkdirSync(path.dirname(target), {recursive:true});
    const raw = Buffer.from(JSON.stringify(value));
    fs.writeFileSync(target, raw);
    return {ref, sha256:hash(raw)};
  };
  const gitDir = fs.realpathSync(execFileSync('git', ['rev-parse', '--absolute-git-dir'], {cwd:linked, encoding:'utf8'}).trim());
  const commonDir = fs.realpathSync(path.resolve(linked, execFileSync('git', ['rev-parse', '--git-common-dir'], {cwd:linked, encoding:'utf8'}).trim()));
  const identity = put(runtime+'/'+f.workflow+'-evidence/core-worktree-identity.json', {
    worktree:fs.realpathSync(linked), git_dir:gitDir, common_dir:commonDir
  });
  f.state.execution.project_knowledge.contract_profile = 'knowledge-core/harness-v1';
  f.state.execution.project_knowledge.worktree_identity = identity;
  put(f.stateRef, f.state);
  put(runtime+'/.knowledge-core-worktree-occupant.json', {
    workflow_id:f.workflow, identity
  });
  const ownerSession = path.join(linked, 'main.jsonl');
  fs.writeFileSync(ownerSession, '{}\n');
  put(f.bindingRef, {contract:'knowledge-core-session-binding/v1', workflow_id:f.workflow,
    state_ref:f.stateRef, workspace:fs.realpathSync(linked), session_sha256:hash(Buffer.from(fs.realpathSync.native(ownerSession)))});
  const foreignSession = path.join(linked, 'foreign.jsonl');
  fs.writeFileSync(foreignSession, '{}\n');
  const foreign = {cwd:linked, agent:{kind:'main'}, sessionManager:{getSessionFile:()=>foreignSession}};
  const owner = {cwd:linked, agent:{kind:'main'}, sessionManager:{getSessionFile:()=>ownerSession}};
  return {linked, foreign, owner, f, put, identity};
}

const REPO_ROOT = path.resolve(fileURLToPath(new URL('../../', import.meta.url)));
const canonicalValue = value => Array.isArray(value)
  ? value.map(canonicalValue)
  : value && typeof value === 'object'
    ? Object.fromEntries(Object.keys(value).sort().map(key => [key, canonicalValue(value[key])]))
    : value;
const canonical = value => Buffer.from(JSON.stringify(canonicalValue(value)) + '\n');

const FIXTURE_SCRIPT = String.raw`
import argparse, hashlib, io, json, os, re, subprocess, sys, tempfile
from contextlib import redirect_stdout
from pathlib import Path
cfg = json.loads(sys.argv[1])
REPO = Path(cfg["repo"])
sys.path.insert(0, str(REPO / ".agents/scripts"))
sys.path.insert(0, str(REPO / ".agents/tests"))
from knowledge_bootstrap import canonical_bytes, fragment
from check_knowledge_targets import status_preview, digest_bytes
import knowledge_worktree as worktree
import knowledge_owner_recovery as owner
from knowledge_lifecycle import current_binding
LOCAL = "local_operator_cooperative"

def sdig(p):
    return hashlib.sha256(os.path.realpath(p).encode()).hexdigest()

def write(root, ref, value):
    raw = canonical_bytes(value)
    target = root / ref
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(raw)
    return {"ref": ref, "sha256": digest_bytes(raw)}

def state_of(root, wf):
    return json.loads((root / (".agents/orchestration/runtime/" + wf + ".json")).read_bytes())

def save_state(root, wf, state):
    (root / (".agents/orchestration/runtime/" + wf + ".json")).write_bytes(canonical_bytes(state))

def arm(root, wf, native_owner, owner_epoch):
    state = state_of(root, wf)
    k = state["execution"]["project_knowledge"]
    k["intent"] = {"sha256": "a" * 64}
    value = {"contract": "knowledge-core-boundary/v1", "workflow_id": wf, "dispatch_id": "d1",
             "role": "req_analyzer", "state": "QUICK_ANALYSIS", "intent_digest": "a" * 64,
             "native_owner": native_owner, "owner_epoch": owner_epoch,
             "allowed_paths": ["src/a.py"],
             "baseline": {"ref": ".agents/orchestration/runtime/" + wf + "-evidence/baseline.json",
                          "sha256": "b" * 64}}
    pointer = write(root, ".agents/orchestration/runtime/" + wf + "-evidence/boundary.json", value)
    k["outstanding_boundary"] = pointer
    save_state(root, wf, state)
    return pointer

if cfg["mode"] == "enroll":
    base = Path(tempfile.mkdtemp(prefix="core-guard-"))
    main = base / "main"
    main.mkdir()
    subprocess.run(["git", "init", "-q", str(main)], check=True)
    (main / ".gitignore").write_text(".agents/orchestration/runtime/\n", encoding="utf-8")
    (main / "anchor.txt").write_text("fixture\n", encoding="utf-8")
    subprocess.run(["git", "-C", str(main), "-c", "user.name=Fixture", "-c", "user.email=fixture@example.invalid", "add", "."], check=True)
    subprocess.run(["git", "-C", str(main), "-c", "user.name=Fixture", "-c", "user.email=fixture@example.invalid", "commit", "-qm", "anchor"], check=True)
    linked = base / "linked"
    subprocess.run(["git", "-C", str(main), "worktree", "add", "--detach", str(linked)], check=True, capture_output=True)
    wf = "wf-test"
    runtime = linked / ".agents/orchestration/runtime"
    (runtime / (wf + "-evidence")).mkdir(parents=True)
    (linked / ".agents/project-knowledge.json").write_text('{"mode":"disabled"}', encoding="utf-8")
    preview = {}
    status_preview(linked, argparse.Namespace(policy_snapshot=None), preview)
    policy = write(linked, ".agents/orchestration/runtime/" + wf + "-evidence/knowledge-policy.json", preview["policy_snapshot"])
    git_dir = Path((linked / ".git").read_text().strip().removeprefix("gitdir: ")).resolve()
    common_dir = (git_dir / (git_dir / "commondir").read_text().strip()).resolve()
    identity = write(linked, ".agents/orchestration/runtime/" + wf + "-evidence/core-worktree-identity.json",
                     {"worktree": str(linked.resolve()), "git_dir": str(git_dir), "common_dir": str(common_dir)})
    write(linked, ".agents/orchestration/runtime/.knowledge-core-worktree-occupant.json",
          {"workflow_id": wf, "identity": identity})
    initial_session = linked / "initial.jsonl"
    next_session = linked / "next.jsonl"
    for session in (initial_session, next_session):
        session.write_text("{}\n", encoding="utf-8")
    write(linked, ".agents/orchestration/runtime/" + wf + "-evidence/core-session-binding.json",
          {"contract": "knowledge-core-session-binding/v1", "workflow_id": wf,
           "state_ref": ".agents/orchestration/runtime/" + wf + ".json",
           "workspace": str(linked.resolve()), "session_sha256": sdig(initial_session)})
    state = {"workflow_id": wf, "workflow_name": "wf_quick_update", "workflow_definition_version": 6,
             "current_state": "QUICK_ANALYSIS", "active_agent": "req_analyzer", "status": "running",
             "history": [], "metadata": {"raw_context": {"agent_outputs": []}},
             "execution": {"project_knowledge": fragment(policy, profile="knowledge-core/harness-v1",
                                                         worktree_identity=identity)}}
    save_state(linked, wf, state)
    choice = write(linked, ".agents/orchestration/runtime/" + wf + "-evidence/trust-choice.json",
                   {"answer": {"recovery_mode": LOCAL}, "accepted_assurance_limit": "fixture limit"})
    enrolled = owner.enroll(linked, state, {"mode": LOCAL, "trust_choice": choice})
    state["execution"]["project_knowledge"] = enrolled["project_knowledge"]
    save_state(linked, wf, state)
    print(json.dumps({"root": str(linked), "base": str(base), "workflow": wf,
        "stateRef": ".agents/orchestration/runtime/" + wf + ".json",
        "initialSession": str(initial_session), "nextSession": str(next_session),
        "initialOwner": sdig(initial_session), "nextOwner": sdig(next_session)}))
elif cfg["mode"] == "transfer":
    root = Path(cfg["root"])
    wf = cfg["workflow"]
    new_owner = sdig(cfg["nextSession"])
    from knowledge_operator_recovery import main as operator_main
    class Console:
        def __init__(self):
            self.lines = []
            self.tail = ""
        def _emit(self, text=""):
            self.tail = str(text)
            self.lines.append(self.tail)
        write_line = print = write = writeln = output = _emit
        def read_line(self, prompt=""):
            text = str(prompt) + "\n" + self.tail
            token = re.findall(re.escape(wf) + r" ([0-9a-f]{12})", "\n".join(self.lines + [str(prompt)]))
            if re.search(re.escape(wf) + r" [0-9a-f]{12}", text):
                return wf + " " + token[-1]
            if "NO-RESTART" in text:
                return "NO-RESTART"
            if "STOPPED" in text:
                return "STOPPED"
            if "reason" in text.lower():
                return "fixture reason"
            if "declared_by" in text.lower() or "declared by" in text.lower():
                return "fixture-operator"
            return ""
        input = readline = prompt = read_line
    console = Console()
    captured = io.StringIO()
    with redirect_stdout(captured):
        rc = operator_main(["recover", "--root", str(root), "--workflow", wf,
                            "--new-owner", new_owner], console=console)
    state = state_of(root, wf)
    k = state["execution"]["project_knowledge"]
    current = current_binding(root, wf)["session_sha256"]
    pointer = arm(root, wf, current, len(k.get("owner_transfers", [])))
    print(json.dumps({"rc": rc, "pointer": pointer, "owner": current,
                      "transfers": len(k.get("owner_transfers", []))}))
elif cfg["mode"] == "arm":
    root = Path(cfg["root"])
    wf = cfg["workflow"]
    native_owner = cfg.get("nativeOwner")
    if native_owner == "current":
        native_owner = current_binding(root, wf)["session_sha256"]
    pointer = arm(root, wf, native_owner, cfg["ownerEpoch"])
    print(json.dumps({"pointer": pointer}))
`;

function runFixture(mode, config) {
  const output = execFileSync(process.env.PYTHON || 'python', ['-', JSON.stringify({mode, repo: REPO_ROOT, ...config})],
    {input: FIXTURE_SCRIPT, encoding: 'utf8', cwd: REPO_ROOT, maxBuffer: 16 * 1024 * 1024});
  return JSON.parse(output);
}

function enrolledFixture(t) {
  const fixture = runFixture('enroll', {});
  t.after(() => {
    const base = path.resolve(fixture.base);
    assert.ok(path.basename(base).startsWith('core-guard-'), 'unexpected fixture base ' + base);
    fs.rmSync(base, {recursive: true, force: true});
  });
  fixture.statePath = path.join(fixture.root, fixture.stateRef);
  fixture.readState = () => JSON.parse(fs.readFileSync(fixture.statePath, 'utf8'));
  fixture.writeState = state => fs.writeFileSync(fixture.statePath, canonical(state));
  fixture.write = (ref, value) => {
    const raw = canonical(value);
    const target = path.join(fixture.root, ref);
    fs.mkdirSync(path.dirname(target), {recursive: true});
    fs.writeFileSync(target, raw);
    return {ref, sha256: hash(raw)};
  };
  fixture.ctx = file => ({cwd: fixture.root, agent: {kind: 'main'}, sessionManager: {getSessionFile: () => file}});
  fixture.original = fixture.ctx(fixture.initialSession);
  fixture.next = fixture.ctx(fixture.nextSession);
  return fixture;
}

function claimRunnerFor(fixture) {
  let claims = 0;
  const run = (root, workflow, expected, request) => {
    const state = JSON.parse(fs.readFileSync(path.join(root, fixture.stateRef), 'utf8'));
    const req = JSON.parse(fs.readFileSync(path.join(root, request.ref), 'utf8'));
    state.execution.project_knowledge.dispatch_claim = req.claim;
    fs.writeFileSync(path.join(root, fixture.stateRef), canonical(state));
    claims += 1;
  };
  run.count = () => claims;
  return run;
}

function markedEvent(fixture, pointer, toolCallId = 'call-1') {
  const boundary = JSON.parse(fs.readFileSync(path.join(fixture.root, pointer.ref), 'utf8'));
  return {toolName: 'task', toolCallId, input: {tasks: [{agent: boundary.role,
    task: 'Assignment\nKNOWLEDGE_CORE_BOUNDARY ' + boundary.dispatch_id + ' ' + pointer.sha256}]}};
}

function countSpawns(run) {
  const original = cp.spawnSync;
  const counts = {git: 0, python: 0};
  cp.spawnSync = (command, ...rest) => {
    if (command === 'git' && Array.isArray(rest[0]) && rest[0][0] === 'rev-parse') counts.git += 1;
    else if (command === 'python' || command === 'python3') counts.python += 1;
    return original(command, ...rest);
  };
  syncBuiltinESMExports();
  try {
    return {...run(), counts};
  } finally {
    cp.spawnSync = original;
    syncBuiltinESMExports();
  }
}

test('shared_checkout: unrelated main tasks and writes ignore another workflow checkout files', async t => {
  const {foreign, owner, linked} = occupiedLinkedFixture(t);
  const guard = createCoreTaskGuard();
  for (const ctx of [owner, foreign]) {
    assert.equal(guard.before({toolName:'task', input:{agent:'thinker', task:'inspect'}}, ctx), undefined);
  }
  for (const agent of ['explorer', 'implementer']) {
    assert.equal(guard.before({toolName:'task', toolCallId:'independent-'+agent,
      input:{agent, task:'independent work'}}, foreign), undefined);
  }
  assert.equal(guard.guardWrite({toolName:'edit', input:{path:path.join(linked, 'src/a.py')}}, foreign), undefined);
});

test('shared_checkout: read-only bypass leaves corrupt checkout bytes and cannot edit binding authority', t => {
  const {linked,owner,f,put}=occupiedLinkedFixture(t);
  const guard=createCoreTaskGuard(()=>assert.fail('must not claim'));
  guard.bind(f.workflow,owner);
  const occupant=path.join(linked,'.agents/orchestration/runtime/.knowledge-core-worktree-occupant.json');
  fs.writeFileSync(occupant,'{');
  for(const toolName of ['read','grep','glob','find','ls'])
    assert.equal(guard.guardWrite({toolName,input:{path:'anchor.txt'}},owner),undefined);
  const thinker={toolName:'task',input:{agent:'thinker',task:'Inspect only'}};
  assert.equal(guard.guardWrite(thinker,owner),undefined);
  assert.equal(guard.before(thinker,owner),undefined);
  assert.equal(guard.guardWrite({toolName:'edit',input:{path:f.bindingRef}},owner).block,true);
  assert.equal(fs.readFileSync(occupant,'utf8'),'{');
});

test('VP-035 correction marker, child limits and lifecycle replay retain original claim', t => {
  const {linked, owner, foreign, f, put}=occupiedLinkedFixture(t);
  const k=f.state.execution.project_knowledge;
  const folder='.agents/orchestration/runtime/'+f.workflow+'-evidence/';
  const parentClaim=put(folder+'parent-claim.json',{contract:'knowledge-core-dispatch-claim/v1',
    workflow_id:f.workflow,boundary:f.boundary,dispatch_id:'d1',intent_digest:'a'.repeat(64)});
  k.dispatch_claim=parentClaim;
  const report=folder+'ordinary-return.md';
  const boundary=put(folder+'correction-boundary.json',{
    contract:'knowledge-core-correction-boundary/v1',workflow_id:f.workflow,
    parent_boundary:f.boundary,parent_claim:parentClaim,parent_dispatch_id:'d1',
    dispatch_id:'d1-c1',index:1,role:'implementer',state:'IMPLEMENTATION',
    intent_digest:'a'.repeat(64),allowed_paths:[report],
    native_owner:hash(Buffer.from(fs.realpathSync.native(owner.sessionManager.getSessionFile())))});
  k.correction_boundary=boundary;
  put(f.stateRef,f.state);
  let claims=0;
  const guard=createCoreTaskGuard((root,workflow,expected,request,operation)=>{
    assert.equal(operation,'correction-claim');
    assert.equal(expected,hash(fs.readFileSync(path.join(root,f.stateRef))));
    const value=JSON.parse(fs.readFileSync(path.join(root,request.ref),'utf8'));
    assert.deepEqual(value.boundary,boundary);
    k.correction_claim=value.claim;
    put(f.stateRef,f.state);
    claims++;
  });
  guard.bind(f.workflow,owner);
  const evt={toolName:'task',toolCallId:'correction-call',input:{tasks:[{
    agent:'implementer',task:'KNOWLEDGE_CORE_CORRECTION d1 1 '+boundary.sha256}]}};
  assert.equal(guard.before(evt,foreign).block,true);
  assert.equal(guard.before({...evt,input:{tasks:[{agent:'tester',task:evt.input.tasks[0].task}]}},owner).block,true);
  assert.equal(guard.before(evt,owner,{commit:false}),undefined);
  assert.equal(guard.before(evt,owner),undefined);
  assert.equal(claims,1);
  assert.equal(guard.before(evt,owner).block,true);
  const childFile=path.join(linked,'correction-child.jsonl');
  fs.writeFileSync(childFile,'{}\n');
  const native={parentToolCallId:evt.toolCallId,index:0,agent:'implementer',id:'correction-child',sessionFile:childFile};
  guard.lifecycle({...native,status:'started'});
  const child={cwd:linked,agent:{kind:'sub',id:native.id},sessionManager:{getSessionFile:()=>childFile}};
  assert.equal(guard.guardWrite({toolName:'read',input:{path:report}},child),undefined);
  assert.equal(guard.guardWrite({toolName:'write',input:{path:path.join(linked,report)}},child),undefined);
  for(const toolName of ['bash','edit','task']) {
    const result=toolName==='task'?guard.before({toolName,input:{agent:'thinker',task:'nested'}},child):
      guard.guardWrite({toolName,input:{path:path.join(linked,'src/a.py')}},child);
    assert.equal(result?.block,true,toolName);
  }
  guard.lifecycle({...native,id:'foreign-child',status:'completed'});
  const terminal=path.join(linked,folder+'core-lifecycle-'+boundary.sha256+'-terminal.json');
  assert.equal(fs.existsSync(terminal),false);
  guard.lifecycle({...native,status:'completed'});
  const original=fs.readFileSync(terminal);
  const dir=path.join(linked,folder);
  // After settlement the original parent claim remains. A restarted guard
  // must locate the correction admission by call identity, not parent claim.
  delete k.correction_boundary;
  delete k.correction_claim;
  put(f.stateRef,f.state);
  const restarted=createCoreTaskGuard();
  restarted.bind(f.workflow,owner);
  const before=fs.readdirSync(dir).sort();
  restarted.lifecycle({...native,status:'started'});
  restarted.lifecycle({...native,status:'completed'});
  assert.deepEqual(fs.readdirSync(dir).sort(),before);
  restarted.lifecycle({...native,id:'foreign-after-restart',status:'completed'});
  assert.equal(fs.readdirSync(dir).length,before.length+1);
  assert.deepEqual(fs.readFileSync(terminal),original);
  assert.deepEqual(JSON.parse(fs.readFileSync(path.join(linked,f.stateRef))).execution.project_knowledge.dispatch_claim,parentClaim);
});

test('shared_checkout: terminal release leaves foreign checkout bytes untouched', t => {
  const {linked,owner,f,put,identity}=occupiedLinkedFixture(t);
  const occupantRef='.agents/orchestration/runtime/.knowledge-core-worktree-occupant.json';
  const occupantPath=path.join(linked,occupantRef);
  const guard=createCoreTaskGuard(()=>assert.fail('must not claim'),()=>assert.fail('must not bootstrap'),
    null,()=>{},()=>assert.fail('checkout occupant recovery is retired'));
  guard.bind(f.workflow,owner);
  f.state.current_state='CANCELLED';f.state.status='cancelled';
  delete f.state.execution.project_knowledge.outstanding_boundary;
  put(f.stateRef,f.state);
  fs.unlinkSync(path.join(linked,f.bindingRef));
  put(occupantRef,{workflow_id:'foreign',identity});
  const foreign=fs.readFileSync(occupantPath);
  let released;
  assert.doesNotThrow(()=>{released=guard.release(f.workflow,owner);},'foreign checkout bytes cannot veto terminal release');
  assert.equal(released.status,'released');
  assert.deepEqual(fs.readFileSync(occupantPath),foreign);
});

test('shared_checkout: ordinary foreign edit admission preserves source bytes', t => {
  const {linked, foreign} = occupiedLinkedFixture(t);
  const source = path.join(linked, 'src/a.py');
  fs.mkdirSync(path.dirname(source), {recursive:true});
  fs.writeFileSync(source, 'original\n');
  const before = fs.readFileSync(source);
  assert.equal(createCoreTaskGuard().guardWrite({toolName:'edit', input:{path:source}}, foreign), undefined);
  assert.deepEqual(fs.readFileSync(source), before);
});

test('core task consumes one claim independent of advisor ledger', t => {
  const f = fixture(t);
  execFileSync('git',['init','-q'],{cwd:f.root});
  fs.writeFileSync(path.join(f.root,'.git/info/exclude'),'.agents/orchestration/runtime/\n');
  let calls = 0;
  const guard = createCoreTaskGuard((root, workflow, expected, request) => {
    calls++;
    assert.equal(workflow, f.workflow);
    assert.equal(expected, hash(fs.readFileSync(path.join(root, f.stateRef))));
    const req = JSON.parse(fs.readFileSync(path.join(root, request.ref), 'utf8'));
    assert.deepEqual(req.boundary, f.boundary);
    f.state.execution.project_knowledge.dispatch_claim = req.claim;
    f.put(f.stateRef, f.state);
  });
  guard.bind(f.workflow, f.ctx);
  assert.equal(guard.before(f.event, f.ctx, {commit:false}), undefined);
  assert.equal(calls,0);
  assert.equal(f.state.execution.project_knowledge.dispatch_claim,undefined);
  assert.equal(guard.before(f.event, f.ctx), undefined);
  assert.equal(guard.before(f.event, f.ctx).block, true);
  assert.equal(calls, 1);
  const prefix='.agents/orchestration/runtime/'+f.workflow+'-evidence/core-lifecycle-'+f.boundary.sha256;
  const admitted=JSON.parse(fs.readFileSync(path.join(f.root,prefix+'-admitted.json'),'utf8'));
  assert.equal(admitted.tool_call_id,'call-1');
  assert.deepEqual(admitted.claim,f.state.execution.project_knowledge.dispatch_claim);
  const sessionFile=path.join(f.root,'actual-child.jsonl');fs.writeFileSync(sessionFile,'{}\n');
  const evt={parentToolCallId:'call-1',index:0,agent:'implementer',id:'actual-child',sessionFile};
  guard.lifecycle({...evt,status:'completed'});
  assert.equal(fs.existsSync(path.join(f.root,prefix+'-terminal.json')),false);
  guard.lifecycle({...evt,status:'started'});
  assert.equal(fs.existsSync(path.join(f.root,prefix+'-started.json')),true);
  guard.lifecycle({...evt,id:'foreign',status:'completed'});
  assert.equal(fs.existsSync(path.join(f.root,prefix+'-terminal.json')),false);
  const restarted=createCoreTaskGuard();
  restarted.attach(f.ctx);
  restarted.lifecycle({...evt,status:'aborted'});
  const terminal=JSON.parse(fs.readFileSync(path.join(f.root,prefix+'-terminal.json'),'utf8'));
  assert.equal(terminal.status,'aborted');
  assert.equal(terminal.child_id,'actual-child');
  assert.equal(guard.guardWrite({toolName:'write',input:{path:prefix+'-terminal.json'}},f.ctx).block,true);
});

test('VP-022 native lifecycle replay preserves terminal evidence', t => {
  const f = fixture(t);
  gitIgnoreRuntime(f);
  const guard = createCoreTaskGuard((root, workflow, expected, request) => {
    f.state.execution.project_knowledge.dispatch_claim = JSON.parse(fs.readFileSync(path.join(root, request.ref), 'utf8')).claim;
    f.put(f.stateRef, f.state);
  });
  guard.bind(f.workflow, f.ctx);
  assert.equal(guard.before(f.event, f.ctx), undefined);
  const child = path.join(f.root, 'actual-child.jsonl');
  fs.writeFileSync(child, '{}\n');
  const evt = {parentToolCallId:'call-1', index:0, agent:'implementer', id:'actual-child', sessionFile:child};
  guard.lifecycle({...evt, status:'started'});
  guard.lifecycle({...evt, status:'completed'});
  const dir = path.join(f.root, '.agents/orchestration/runtime', f.workflow + '-evidence');
  const terminal = path.join(dir, 'core-lifecycle-' + f.boundary.sha256 + '-terminal.json');
  const original = fs.readFileSync(terminal);
  const script = `
    import fs from 'node:fs';
    import {createCoreTaskGuard} from ${JSON.stringify(new URL('../scripts/knowledge-core-task-guard.mjs', import.meta.url).href)};
    const {root, workflow, session, evt, dir, probe} = JSON.parse(process.argv[1]);
    const ctx = {cwd:root, agent:{kind:'main'}, sessionManager:{getSessionFile:()=>session}};
    const guard = createCoreTaskGuard();
    guard.bind(workflow, ctx);
    if (probe) guard.lifecycle({...evt, id:'foreign-child', status:'completed'});
    const before = fs.readdirSync(dir).sort();
    if (probe) guard.lifecycle({...evt, status:'started'});
    guard.lifecycle({...evt, status:'completed'});
    process.stdout.write(JSON.stringify({before, after:fs.readdirSync(dir).sort()}));
  `;
  const replay = probe => JSON.parse(execFileSync(process.execPath, ['--input-type=module', '-e', script,
    JSON.stringify({root:f.root, workflow:f.workflow, session:f.sessionFile, evt, dir, probe})],
    {encoding:'utf8'}));
  const claimed = replay(true);
  delete f.state.execution.project_knowledge.dispatch_claim;
  f.put(f.stateRef, f.state);
  const cleared = replay(false);
  assert.equal(claimed.before.filter(name => name.endsWith('-lifecycle-rejected.json')).length, 1,
    'fresh process must restore the persisted admission before replay');
  assert.deepEqual(claimed.after, claimed.before, 'exact replay must not add a file');
  assert.deepEqual(cleared.after, cleared.before, 'terminal replay after claim clearance must not add a file');
  assert.deepEqual(fs.readFileSync(terminal), original);
  assert.equal(fs.existsSync(path.join(dir, 'core-parent-live.json')), false);
});

test('VP-030 conflicting lifecycle events preserve native records', t => {
  const f = fixture(t);
  gitIgnoreRuntime(f);
  const guard = createCoreTaskGuard((root, workflow, expected, request) => {
    f.state.execution.project_knowledge.dispatch_claim = JSON.parse(fs.readFileSync(path.join(root, request.ref), 'utf8')).claim;
    f.put(f.stateRef, f.state);
  });
  guard.bind(f.workflow, f.ctx);
  assert.equal(guard.before(f.event, f.ctx), undefined);
  const child = path.join(f.root, 'actual-child.jsonl');
  fs.writeFileSync(child, '{}\n');
  const evt = {parentToolCallId:'call-1', index:0, agent:'implementer', id:'actual-child', sessionFile:child};
  const dir = path.join(f.root, '.agents/orchestration/runtime', f.workflow + '-evidence');
  const terminal = path.join(dir, 'core-lifecycle-' + f.boundary.sha256 + '-terminal.json');
  const rejected = () => fs.readdirSync(dir).filter(name => name.endsWith('-lifecycle-rejected.json'));
  guard.lifecycle({...evt, status:'completed'});
  assert.equal(fs.existsSync(terminal), false);
  assert.equal(rejected().length, 1);
  guard.lifecycle({...evt, status:'started'});
  guard.lifecycle({...evt, status:'completed'});
  const original = fs.readFileSync(terminal);
  guard.lifecycle({...evt, status:'aborted'});
  assert.equal(rejected().length, 2);
  const other = path.join(f.root, 'other-child.jsonl');
  fs.writeFileSync(other, '{}\n');
  guard.lifecycle({...evt, id:'foreign-child', status:'started'});
  guard.lifecycle({...evt, sessionFile:other, status:'started'});
  assert.equal(rejected().length, 4);
  assert.deepEqual(fs.readFileSync(terminal), original);
});

const RETIRED_PROFILES=['knowledge-core/b1-v1','knowledge-core/b2-v1','knowledge-core/b3-v1','knowledge-core/b4-v1','knowledge-core/flex-v1'];

const UNSUPPORTED_PROFILE_REASON='Knowledge core candidate: unsupported explicit core contract profile; compatible reader required';

test('retired_profile: every retired pin is rejected before claim exactly like an unknown identity', t => {
  let claimCalls=0;
  const guard=createCoreTaskGuard(()=>{claimCalls++;assert.fail('retired or unknown profile must not claim');});
  const f=fixture(t);
  const k=f.state.execution.project_knowledge;
  // The unknown control runs first; every retired row must match it exactly.
  const rows=['unknown',...RETIRED_PROFILES].map(profile=>[profile+' bare',{contract_profile:profile}]);
  rows.push(['b3 retry accounting',{contract_profile:'knowledge-core/b3-v1',retry_policy:{}}]);
  rows.push(['b4 populated window',{contract_profile:'knowledge-core/b4-v1',retry_policy:{},
    plan_control_window:{ref:'.agents/orchestration/runtime/'+f.workflow+'-evidence/window.json',sha256:'a'.repeat(64)}}]);
  rows.push(['flex-v1 open record',{contract_profile:'knowledge-core/flex-v1',
    tester_open:{ref:'.agents/orchestration/runtime/'+f.workflow+'-evidence/open.json',sha256:'a'.repeat(64)}}]);
  const saved=JSON.stringify(k);
  const evidenceDir=path.join(f.root,'.agents/orchestration/runtime',f.workflow+'-evidence');
  const inventory=()=>fs.readdirSync(evidenceDir).sort();
  let control;
  for(const [label,fields] of rows){
    for(const key of Object.keys(k)) delete k[key];
    Object.assign(k,JSON.parse(saved),fields);
    f.put(f.stateRef,f.state);
    const before=fs.readFileSync(path.join(f.root,f.stateRef));
    const files=inventory();
    const verdict=guard.before(f.event,f.ctx,{commit:true});
    assert.equal(verdict?.block,true,label);
    assert.equal(verdict.reason,UNSUPPORTED_PROFILE_REASON,label);
    control??=verdict;
    assert.deepEqual(verdict,control,label);
    assert.equal(claimCalls,0,label);
    const after=fs.readFileSync(path.join(f.root,f.stateRef));
    assert.deepEqual(after,before,label);
    const persisted=JSON.parse(after).execution.project_knowledge;
    assert.equal('dispatch_claim' in persisted,false,label);
    assert.equal('correction_claim' in persisted,false,label);
    assert.deepEqual(inventory(),files,label);
    assert.equal(inventory().some(name=>/claim|request|admission/.test(name)),false,label);
  }
});

test('unprofiled lane never admits tester-retirement evidence or retry accounting', t => {
  const f=fixture(t), guard=createCoreTaskGuard(()=>assert.fail('dry run must not claim'));
  const k=f.state.execution.project_knowledge;
  assert.equal(guard.before(f.event,f.ctx,{commit:false}),undefined);
  for(const [label,fields] of [
    ['retry accounting',{retry_policy:{}}],
    ['tester retirement evidence',{tester_open:{}}]]){
    const saved=JSON.stringify(k);
    Object.assign(k,fields);
    f.put(f.stateRef,f.state);
    assert.equal(guard.before(f.event,f.ctx,{commit:false}).block,true,label);
    for(const key of Object.keys(k)) delete k[key];
    Object.assign(k,JSON.parse(saved));
    f.put(f.stateRef,f.state);
  }
});

test('explicit S profile accepted by the native guard only with its typed v2 retry pin and S-only fields', t => {
  const f=fixture(t), guard=createCoreTaskGuard(()=>assert.fail('dry run must not claim'));
  const k=f.state.execution.project_knowledge;
  const dir='.agents/orchestration/runtime/'+f.workflow+'-evidence/';
  const retry={contract:'knowledge-core-retry-policy/v2',workflow_id:f.workflow,workflow_name:f.state.workflow_name,
    knowledge_policy:k.policy,profile:'knowledge-core/flex-v2',defaults:{},workflow_overrides:{},role_overrides:{},effective:{}};
  k.contract_profile='knowledge-core/flex-v2';
  k.retry_policy=retry;
  k.retry_policy_ref=f.put(dir+'core-retry-policy.json',retry);
  f.put(f.stateRef,f.state);
  assert.equal(guard.before(f.event,f.ctx,{commit:false}),undefined);
  const blocked=(label,mutate)=>{
    const saved=JSON.stringify(k);
    mutate();
    f.put(f.stateRef,f.state);
    const verdict=guard.before(f.event,f.ctx,{commit:false});
    assert.equal(verdict?.block,true,label);
    for(const key of Object.keys(k)) delete k[key];
    Object.assign(k,JSON.parse(saved));
  };
  // A B-family v1 retry contract cannot stand under the S identity.
  blocked('v1 contract under S',()=>{k.retry_policy={...retry,contract:'knowledge-core-retry-policy/v1'};});
  // A pin that differs from the immutable bootstrap snapshot is refused.
  blocked('pin differs from snapshot',()=>{k.retry_policy={...retry,effective:{max_execution_attempts:99}};});
  blocked('missing pin',()=>{delete k.retry_policy;});
  // S cannot carry Harness or native ownership.
  blocked('worktree identity',()=>{k.worktree_identity={ref:dir+'core-worktree-identity.json',sha256:'a'.repeat(64)};});
  // The correction head is S-only and must be an evidence pointer.
  blocked('malformed correction head',()=>{k.correction_head='head';});
  k.correction_head={ref:dir+'correction-head.json',sha256:'c'.repeat(64)};
  f.put(f.stateRef,f.state);
  assert.equal(guard.before(f.event,f.ctx,{commit:false}),undefined);
  // Retired and unknown identities never accept S-only fields.
  k.contract_profile='knowledge-core/flex-v1';
  delete k.retry_policy;delete k.retry_policy_ref;
  f.put(f.stateRef,f.state);
  assert.equal(guard.before(f.event,f.ctx,{commit:false}).block,true);
  k.contract_profile='knowledge-core/flex-v3';
  f.put(f.stateRef,f.state);
  assert.equal(guard.before(f.event,f.ctx,{commit:false}).block,true);
});

test('VP-024 guard admits legacy harness without checkout ownership', t => {
  const {f,owner,linked}=occupiedLinkedFixture(t);
  fs.unlinkSync(path.join(linked,'.agents/orchestration/runtime/.knowledge-core-worktree-occupant.json'));
  fs.unlinkSync(path.join(linked,f.state.execution.project_knowledge.worktree_identity.ref));
  const guard=createCoreTaskGuard(()=>assert.fail('dry run must not claim'));
  assert.doesNotThrow(()=>guard.bind(f.workflow,owner),'legacy identity absence cannot veto bind');
  assert.equal(guard.before(f.event,owner,{commit:false}),undefined);
});

test('wrong role in TESTING is diagnosed before tester-open precondition', t => {
  const f=fixture(t);
  f.state.current_state='TESTING';f.state.active_agent='tester';
  f.put(f.stateRef,f.state);
  const guard=createCoreTaskGuard(()=>assert.fail('must not claim'));
  const verdict=guard.before(f.event,f.ctx);
  assert.equal(verdict.block,true);
  assert.match(verdict.reason,/role or state mismatch/);
});

test('missing marker, wrong role or mixed task fail closed for the bound workflow', t => {
  const f = fixture(t);
  const guard = createCoreTaskGuard(() => assert.fail('must not claim'));
  guard.bind(f.workflow, f.ctx);
  const attempt = (items, ctx=f.ctx) => guard.before({ ...f.event, input: { tasks: items } }, ctx);
  const item = f.event.input.tasks[0];
  assert.equal(attempt([{ ...item, task: 'Assignment' }]).block, true);
  assert.equal(attempt([{ ...item, agent: 'tester' }]).block, true);
  assert.equal(attempt([item, item]).block, true);
});

test('missing arm and marker cannot bypass bound candidate; wrong marker digest is refused', t => {
  const f = fixture(t);
  const guard = createCoreTaskGuard(() => assert.fail('must not claim'));
  guard.bind(f.workflow, f.ctx);
  const ordinary={...f.event,input:{agent:'implementer',task:'ordinary task'}};
  assert.equal(guard.before(ordinary,f.ctx).block,true);
  const wrong={...f.event,input:{tasks:[{agent:'implementer',task:'Assignment\nKNOWLEDGE_CORE_BOUNDARY d1 '+'0'.repeat(64)}]}};
  assert.equal(guard.before(wrong,f.ctx).block,true);
  f.state.workflow_definition_version=5;
  f.put(f.stateRef,f.state);
  assert.equal(guard.before(f.event,f.ctx).block,true);
});

test('legacy binding reconstructs selection while an unrelated session remains unselected', t => {
  const f = fixture(t);
  f.put(LEGACY_LEASE,{contract:'knowledge-core-worktree-lease/v1',workflow_id:f.workflow,boundary:f.boundary});
  const other=path.join(f.root,'other.jsonl');
  fs.writeFileSync(other,'{}\n');
  const otherCtx={...f.ctx,sessionManager:{getSessionFile:()=>other}};
  const guard=createCoreTaskGuard(()=>assert.fail('must not claim'));
  const ordinary={...f.event,input:{agent:'implementer',task:'ordinary task'}};
  assert.equal(guard.before(ordinary,otherCtx),undefined);
  assert.equal(guard.before(ordinary,f.ctx)?.block,true);
  const reopened=createCoreTaskGuard(()=>assert.fail('must not claim'));
  assert.equal(reopened.before(ordinary,f.ctx)?.block,true);
  assert.throws(()=>reopened.bind('wf-other',f.ctx),/session_bound_to_other_workflow/);
  const moduleUrl=new URL('../scripts/knowledge-core-task-guard.mjs',import.meta.url).href;
  const script=`import {createCoreTaskGuard} from ${JSON.stringify(moduleUrl)};
    const [root,session]=process.argv.slice(1);
    const ctx={cwd:root,agent:{kind:'main'},sessionManager:{getSessionFile:()=>session}};
    const result=createCoreTaskGuard().before({toolName:'task',toolCallId:'restart',
      input:{agent:'implementer',task:'ordinary'}},ctx);
    console.log(JSON.stringify({blocked:result?.block===true}));`;
  const result=execFileSync(process.execPath,['--input-type=module','-e',script,f.root,f.sessionFile],{encoding:'utf8'});
  assert.equal(JSON.parse(result).blocked,true);
});

test('shared_checkout: durable detach clears selection without excluding unrelated work or removing binding', t => {
  const f=fixture(t);
  const guard=createCoreTaskGuard(()=>assert.fail('must not claim'));
  const ordinary={...f.event,input:{agent:'implementer',task:'ordinary'}};
  assert.equal(guard.before(ordinary,f.ctx)?.block,true);
  const proof=guard.detachProof(f.workflow,f.ctx);
  const session=sessionIdentity(f.root,f.sessionFile);
  publishSelection(f.root,f.sessionFile,f.workflow,'detach',[proof],null);
  assert.equal(selectionHead(f.root,session.session_sha256).value.action,'detach');
  const reopened=createCoreTaskGuard(()=>assert.fail('must not claim'));
  assert.equal(reopened.before(ordinary,f.ctx),undefined);
  assert.equal(reopened.before(f.event,f.ctx)?.block,true);
  assert.equal(fs.existsSync(path.join(f.root,f.bindingRef)),true);
});

test('ambiguous legacy bindings refuse selection instead of guessing', t => {
  const f=fixture(t);
  const dir='.agents/orchestration/runtime/';
  const other='wf-other';
  f.put(dir+other+'.json',{...f.state,workflow_id:other});
  const binding=JSON.parse(fs.readFileSync(path.join(f.root,f.bindingRef),'utf8'));
  f.put(dir+other+'-evidence/core-session-binding.json',
    {...binding,workflow_id:other,state_ref:dir+other+'.json'});
  const guard=createCoreTaskGuard(()=>assert.fail('must not claim'));
  assert.throws(()=>guard.bind(f.workflow,f.ctx),/ambiguous legacy core association/);
});

test('fresh process refuses uncertain binding provenance and ambiguous live terminal matches', t => {
  const f=fixture(t);
  const binding=JSON.parse(fs.readFileSync(path.join(f.root,f.bindingRef),'utf8'));
  const moduleUrl=new URL('../scripts/knowledge-core-task-guard.mjs',import.meta.url).href;
  const script=`import {createCoreTaskGuard} from ${JSON.stringify(moduleUrl)};
    const [root,session]=process.argv.slice(1);
    const ctx={cwd:root,agent:{kind:'main'},sessionManager:{getSessionFile:()=>session}};
    try { const r=createCoreTaskGuard().before({toolName:'task',toolCallId:'restart',
      input:{agent:'implementer',task:'ordinary'}},ctx);
      console.log(JSON.stringify({blocked:r?.block===true,reason:r?.reason??null}));
    } catch(e) { console.log(JSON.stringify({blocked:true,reason:e.message})); }`;
  const check=()=>JSON.parse(execFileSync(process.execPath,['--input-type=module','-e',script,f.root,f.sessionFile],{encoding:'utf8'}));
  const foreign='f'.repeat(64);
  for(const [name,owner,lineage,blocked] of [
    ['missing',undefined,{},true],['malformed','bad',{},true],
    ['own invalid',binding.session_sha256,{},true],
    ['foreign transfers',foreign,{owner_transfers:[{}]},true],
    ['foreign recovery',foreign,{recovery_authority:{}},true],
    ['foreign no lineage',foreign,{},false]
  ]) {
    const altered={...binding,contract:'invalid',session_sha256:owner};
    if(owner===undefined) delete altered.session_sha256;
    f.put(f.bindingRef,altered);
    f.put(f.stateRef,{...f.state,execution:{project_knowledge:{...f.state.execution.project_knowledge,...lineage}}});
    assert.equal(check().blocked,blocked,name);
  }
  f.put(f.bindingRef,binding);
  f.put(f.stateRef,f.state);
  const other='wf-terminal', dir='.agents/orchestration/runtime/';
  f.put(dir+other+'.json',{...f.state,workflow_id:other,current_state:'COMPLETED'});
  f.put(dir+other+'-evidence/core-session-binding.json',{...binding,workflow_id:other,state_ref:dir+other+'.json'});
  const ambiguous=check();
  assert.equal(ambiguous.blocked,true);
  assert.match(ambiguous.reason,/ambiguous/i);
});

test('invalid unrelated binding cannot reconstruct a selection for this session', t => {
  const f=fixture(t);
  const other=path.join(f.root,'other.jsonl');
  fs.writeFileSync(other,'{}\n');
  const binding=JSON.parse(fs.readFileSync(path.join(f.root,f.bindingRef),'utf8'));
  f.put(f.bindingRef,{...binding,session_sha256:hash(Buffer.from(fs.realpathSync(other))),contract:'invalid'});
  const guard=createCoreTaskGuard(()=>assert.fail('must not claim'));
  assert.equal(guard.before({...f.event,input:{agent:'implementer',task:'ordinary'}},f.ctx),undefined);
});

test('shared_checkout: missing binding ignores checkout files but retains terminal history audit', async t => {
  for (const condition of ['lease','occupant','failed history','verified release']) {
    await t.test(condition, t => {
      const f=fixture(t);
      gitIgnoreRuntime(f);
      const audit=()=>{if(condition==='failed history') throw Error('invalid history');};
      const guard=createCoreTaskGuard(()=>assert.fail('must not claim'),undefined,undefined,audit);
      guard.bind(f.workflow,f.ctx);
      f.state.current_state='CANCELLED'; f.state.status='cancelled';
      delete f.state.execution.project_knowledge.outstanding_boundary;
      f.put(f.stateRef,f.state);
      fs.unlinkSync(path.join(f.root,f.bindingRef));
      if(condition==='lease') f.put(LEGACY_LEASE,{workflow_id:f.workflow});
      if(condition==='occupant') f.put('.agents/orchestration/runtime/.knowledge-core-worktree-occupant.json',{workflow_id:f.workflow});
      const reopened=createCoreTaskGuard(()=>assert.fail('must not claim'),undefined,undefined,audit);
      const ordinary={...f.event,input:{agent:'implementer',task:'ordinary'}};
      const result=reopened.before(ordinary,f.ctx);
      if(condition==='failed history') assert.equal(result?.block,true);
      else assert.equal(result,undefined);
    });
  }
});

test('explicit boundary marker resolves only its own workflow despite another non-terminal runtime', t => {
  const f = fixture(t);
  execFileSync('git',['init','-q'],{cwd:f.root});
  fs.writeFileSync(path.join(f.root,'.git/info/exclude'),'.agents/orchestration/runtime/\n');
  const dir = '.agents/orchestration/runtime/';
  const other = JSON.parse(JSON.stringify({...f.state, workflow_id:'wf-other'}));
  const otherBoundary = f.put(dir+'wf-other-evidence/boundary.json', {contract:'knowledge-core-boundary/v1',
    workflow_id:'wf-other', dispatch_id:'d2', role:'implementer', state:'IMPLEMENTATION',
    intent_digest:'a'.repeat(64), allowed_paths:['src/b.py'], baseline:{ref:dir+'wf-other-evidence/baseline.json',sha256:'b'.repeat(64)}});
  other.execution.project_knowledge.outstanding_boundary = otherBoundary;
  const otherState = f.put(dir+'wf-other.json', other);
  const claimed=[];
  const guard = createCoreTaskGuard((root, workflow, expected, request) => {
    claimed.push(workflow);
    f.state.execution.project_knowledge.dispatch_claim = JSON.parse(fs.readFileSync(path.join(root, request.ref), 'utf8')).claim;
    f.put(f.stateRef, f.state);
  });
  assert.equal(guard.before(f.event, f.ctx), undefined);
  assert.deepEqual(claimed, [f.workflow]);
  assert.equal(hash(fs.readFileSync(path.join(f.root, dir+'wf-other.json'))), otherState.sha256);
});

test('bare recovery authority without an enrolled lineage fails closed with one exact message', t => {
  const f = fixture(t);
  const guard = createCoreTaskGuard(() => assert.fail('must not claim'));
  guard.bind(f.workflow, f.ctx);
  f.state.execution.project_knowledge.recovery_authority = f.put('.agents/orchestration/runtime/wf-test-evidence/authority.json', {fixture:true});
  f.put(f.stateRef, f.state);
  const verdict = guard.before(f.event, f.ctx);
  assert.equal(verdict.block, true);
  assert.equal(verdict.reason, 'Knowledge core candidate: verified owner lineage unavailable');
  let bound;
  try { bound = guard.bind(f.workflow, f.ctx); } catch (error) { assert.equal(error.message, 'verified owner lineage unavailable'); }
  assert.equal(bound, undefined);
});

test('s_rollout: real rooted bootstrap binds only the configured worktree as S', t => {
  const candidate = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..', '..');
  const snapshots = [];
  for (const enabled of [false, true]) {
    const root = fs.mkdtempSync(path.join(os.tmpdir(), 's-rollout-bind-'));
    t.after(() => fs.rmSync(root, {recursive: true, force: true}));
    for (const folder of ['scripts', 'orchestration']) {
      fs.cpSync(path.join(candidate, '.agents', folder), path.join(root, '.agents', folder),
        {recursive: true, filter: source => !['runtime', '__pycache__'].includes(path.basename(source))});
    }
    gitIgnoreRuntime({root});
    const runtime = path.join(root, '.agents/orchestration/runtime');
    fs.mkdirSync(runtime, {recursive: true});
    if (enabled) fs.writeFileSync(path.join(runtime, '.s-rollout.local'),
      JSON.stringify({writer_enabled: true, mode: 'default'}));
    const template = fs.readFileSync(path.join(root,
      '.agents/orchestration/wf_quick_update/state-model.md'), 'utf8').replace(/\r\n/g, '\n');
    const state = JSON.parse(template.match(/## Runtime state template[\s\S]*?```json\n([\s\S]*?)\n```/)[1]);
    const workflow = enabled ? 'configured' : 'held';
    state.workflow_id = workflow;
    state.workflow_definition_version = 6;
    state.metadata.updated_at = '2026-12-18T00:00:00Z';
    const statePath = path.join(runtime, workflow + '.json');
    fs.writeFileSync(statePath, JSON.stringify(state));
    const sessionFile = path.join(root, 'main.jsonl');
    fs.writeFileSync(sessionFile, '{}\n');
    const ctx = {cwd: root, agent: {kind: 'main'}, sessionManager: {getSessionFile: () => sessionFile}};
    const candidateFiles = ['workflow_definition.py', 'knowledge_bootstrap.py', 'knowledge_runtime.py',
      'knowledge_activation.py', 'knowledge_candidate_validation.py', 'knowledge_core.py', 'knowledge_transition.py']
      .map(name => path.join('.agents/scripts', name));
    candidateFiles.push('.agents/orchestration/orchestration.config.json');
    const candidateBytes = candidateFiles.map(name => fs.readFileSync(path.join(root, name)));
    const guard = createCoreTaskGuard();
    assert.equal(guard.bind(workflow, ctx).status, 'bound');
    const retained = fs.readFileSync(statePath);
    const knowledge = JSON.parse(retained).execution.project_knowledge;
    assert.equal(knowledge.contract_profile, enabled ? 'knowledge-core/flex-v2' : undefined,
      'the real child must resolve the selected worktree local default');
    if (enabled) {
      const retry = fs.readFileSync(path.join(root, knowledge.retry_policy_ref.ref));
      assert.equal(hash(retry), knowledge.retry_policy_ref.sha256);
      assert.deepEqual(JSON.parse(retry), knowledge.retry_policy);
      assert.equal(JSON.parse(retry).workflow_id, workflow);
    } else {
      assert.equal(fs.existsSync(path.join(runtime, workflow + '-evidence/core-retry-policy.json')), false);
    }
    const evidence = path.join(runtime, workflow + '-evidence');
    const evidenceBytes = fs.readdirSync(evidence).sort().map(name =>
      [name, hash(fs.readFileSync(path.join(evidence, name)))]);
    assert.equal(guard.bind(workflow, ctx).status, 'already_bound');
    assert.deepEqual(fs.readFileSync(statePath), retained);
    assert.deepEqual(fs.readdirSync(evidence).sort().map(name =>
      [name, hash(fs.readFileSync(path.join(evidence, name)))]), evidenceBytes);
    assert.deepEqual(candidateFiles.map(name => fs.readFileSync(path.join(root, name))), candidateBytes);
    snapshots.push(knowledge);
  }
  assert.notEqual(snapshots[0].contract_profile, snapshots[1].contract_profile);
});

test('fresh explicit bind calls bootstrap and admits only current support role', t=>{
  const f=fixture(t);
  gitIgnoreRuntime(f);
  fs.unlinkSync(path.join(f.root,f.bindingRef));
  f.state.current_state='QUICK_ANALYSIS';
  f.state.active_agent='req_analyzer';
  delete f.state.execution.project_knowledge.intent;
  delete f.state.execution.project_knowledge.outstanding_boundary;
  const policy=f.state.execution.project_knowledge.policy;
  delete f.state.execution.project_knowledge.policy;
  f.put(f.stateRef,f.state);
  let boot=0;
  const guard=createCoreTaskGuard(()=>assert.fail('must not claim'),()=>{boot++;f.state.execution.project_knowledge.policy=policy;f.put(f.stateRef,f.state);},root=>path.join(root,f.bindingRef));
  assert.equal(guard.bind(f.workflow,f.ctx).status,'bound');
  assert.equal(guard.bind(f.workflow,f.ctx).status,'already_bound');
  assert.equal(boot,1);
  assert.equal(guard.before({...f.event,input:{agent:'req_analyzer',task:'analysis'}},f.ctx),undefined);
  assert.equal(guard.before({...f.event,input:{agent:'worker',task:'write'}},f.ctx).block,true);
  const restarted=createCoreTaskGuard(()=>assert.fail('must not claim'));
  assert.equal(restarted.before({...f.event,input:{agent:'req_analyzer',task:'analysis'}},f.ctx),undefined);
});

test('claim publication failure remains blocked', t => {
  const f = fixture(t);
  const guard = createCoreTaskGuard(() => { throw new Error('CAS refused'); });
  assert.equal(guard.before(f.event, f.ctx).block, true);
});

test('binding release requires the selected workflow, verified terminal history and no outstanding work',t=>{
  const f=fixture(t);
  let audits=0;
  const guard=createCoreTaskGuard(()=>assert.fail('must not claim'),()=>assert.fail('must not bootstrap'),
    root=>path.join(root,f.bindingRef),()=>{audits++},(root,workflow,expected,diagnostic)=>{
      assert.equal(diagnostic.state_sha256,expected);
      assert.equal(diagnostic.binding.sha256,hash(fs.readFileSync(path.join(root,f.bindingRef))));
      fs.unlinkSync(path.join(root,f.bindingRef));
    });
  guard.bind(f.workflow,f.ctx);
  assert.throws(()=>guard.release(f.workflow,f.ctx),/terminal/);
  f.state.current_state='DEFERRED';f.state.status='deferred';
  assert.throws(()=>guard.release(f.workflow,f.ctx));
  delete f.state.execution.project_knowledge.outstanding_boundary;
  f.put(f.stateRef,f.state);
  const other=path.join(f.root,'other.jsonl');fs.writeFileSync(other,'{}\n');
  assert.throws(()=>guard.release(f.workflow,{...f.ctx,sessionManager:{getSessionFile:()=>other}}),/select the workflow/);
  assert.equal(guard.release(f.workflow,f.ctx).status,'released');
  assert.equal(audits,1);
  assert.equal(fs.existsSync(path.join(f.root,f.bindingRef)),false);
  assert.equal(guard.before({...f.event,input:{agent:'implementer',task:'DIRECT'}},f.ctx),undefined);
});

test('VP-023 binding selection preserves legacy and sentinel records', async t => {
  for (const mode of ['own', 'same-workflow legacy', 'foreign legacy', 'malformed own']) {
    await t.test(mode, t => {
      const f = fixture(t);
      gitIgnoreRuntime(f);
      const own = path.join(f.root, f.bindingRef);
      const legacy = path.join(f.root, LEGACY_BINDING);
      const value = JSON.parse(fs.readFileSync(own, 'utf8'));
      if (mode !== 'own' && mode !== 'malformed own') fs.unlinkSync(own);
      f.put(LEGACY_BINDING, ['same-workflow legacy', 'malformed own'].includes(mode) ? value : {...value, workflow_id:'wf-other'});
      const oldLegacy = fs.readFileSync(legacy);
      const sentinel = path.join(f.root, '.agents/orchestration/runtime', f.workflow + '-core-update.guard');
      fs.writeFileSync(sentinel, 'sentinel');
      const guard = createCoreTaskGuard(undefined, undefined, undefined, () => {}, (root, workflow, expected, diagnostic) => {
        assert.equal(diagnostic.binding.ref, mode === 'same-workflow legacy' ? LEGACY_BINDING : f.bindingRef);
        fs.unlinkSync(path.join(root, diagnostic.binding.ref));
      });
      if (mode === 'malformed own') {
        fs.writeFileSync(own, '{');
        assert.throws(() => guard.bind(f.workflow, f.ctx));
        assert.deepEqual(fs.readFileSync(legacy), oldLegacy);
      } else {
        assert.equal(guard.bind(f.workflow, f.ctx).status, 'bound');
        f.state.current_state = 'DEFERRED';
        f.state.status = 'deferred';
        delete f.state.execution.project_knowledge.outstanding_boundary;
        f.put(f.stateRef, f.state);
        assert.equal(guard.release(f.workflow, f.ctx).status, 'released');
        if (mode !== 'same-workflow legacy') assert.deepEqual(fs.readFileSync(legacy), oldLegacy);
      }
      assert.equal(fs.readFileSync(sentinel, 'utf8'), 'sentinel');
    });
  }
});

test('bound ordinary direct writes are refused without blocking unrelated artifact writes',t=>{
  const f=fixture(t);
  const guard=createCoreTaskGuard();
  guard.bind(f.workflow,f.ctx);
  for(const ref of [f.stateRef,f.bindingRef,LEGACY_BINDING,LEGACY_LEASE])
    assert.equal(guard.guardWrite({toolName:'write',input:{path:ref}},f.ctx).block,true);
  assert.equal(guard.guardWrite({toolName:'edit',input:{path:'src/a.py'}},f.ctx),undefined);
});

test('F04 bound runtime artifacts require exact claimed dispatch allocation',t=>{
  const f=fixture(t);
  gitIgnoreRuntime(f);
  const prefix='.agents/orchestration/runtime/'+f.workflow+'-evidence/';
  const guard=createCoreTaskGuard();
  guard.bind(f.workflow,f.ctx);
  const main=ref=>guard.guardWrite({toolName:'write',input:{path:ref}},f.ctx);
  const sessionFile=path.join(f.root,'artifact-child.jsonl');
  fs.writeFileSync(sessionFile,'{}\n');
  const child={...f.ctx,agent:{kind:'sub',depth:1,id:'artifact-child',name:'implementer'},
    sessionManager:{getSessionFile:()=>sessionFile}};
  const check=(ref,ctx=child)=>guard.guardWrite({toolName:'write',input:{path:ref}},ctx);
  // CR-01: no claim is necessary for orchestrator-owned preparation evidence.
  for(const ref of ['request.json','baseline.json','preflight.json','boundary.json','decision.json'])
    assert.equal(main(prefix+ref),undefined);
  assert.equal(main(f.stateRef)?.block,true);
  assert.equal(main(prefix+'core-stop-fence-forged.json')?.block,true);
  assert.equal(main('.agents/orchestration/runtime/foreign-evidence/request.json')?.block,true);
  assert.match(check(prefix+'implementation-report.json')?.reason??'',/dispatch identity unavailable/);
  const previous=JSON.parse(fs.readFileSync(path.join(f.root,f.boundary.ref),'utf8'));
  const scratch=prefix+'dispatch-'+hash(Buffer.from('d1'))+'/';
  const allocate={contract:'knowledge-core-dispatch-artifact-allocation/v1',
    workflow_id:f.workflow,dispatch_id:'d1',state:'IMPLEMENTATION',role:'implementer',
    exact_paths:[prefix+'implementation-report.json'],scratch_namespace:scratch};
  const pinned=f.put(f.boundary.ref,{...previous,
    native_owner:hash(Buffer.from(fs.realpathSync.native(f.sessionFile))),
    artifact_allocation:allocate});
  const claim=f.put(prefix+'claim.json',{contract:'knowledge-core-dispatch-claim/v1',
    workflow_id:f.workflow,boundary:pinned,dispatch_id:'d1',intent_digest:'a'.repeat(64)});
  f.state.execution.project_knowledge.outstanding_boundary=pinned;
  f.state.execution.project_knowledge.dispatch_claim=claim;
  f.put(f.stateRef,f.state);
  assert.equal(check(prefix+'implementation-report.json')?.block,true);
  const parentRef=prefix+'core-parent-live.json';
  f.put(parentRef,{contract:'knowledge-core-parent/v1',workflow_id:f.workflow,
    owner:hash(Buffer.from(fs.realpathSync.native(f.sessionFile))),state:'IMPLEMENTATION',
    role:'implementer',entry:hash(Buffer.from(JSON.stringify(f.state.history.at(-1)))),
    id:child.agent.id,session_sha256:hash(Buffer.from(fs.realpathSync.native(sessionFile))),
    claim,boundary:pinned});
  assert.equal(main(prefix+'ordinary-evidence.json'),undefined);
  assert.equal(main(prefix+'return.json'),undefined);
  assert.equal(check(prefix+'implementation-report.json'),undefined);
  assert.equal(check(prefix+'implementation-report.json',{...child,
    sessionManager:f.ctx.sessionManager})?.block,true);
  assert.equal(check(prefix+'implementation-report.json',{...child,
    agent:{kind:'sub',depth:2,id:child.agent.id+'.nested',parentId:child.agent.id,name:'worker'}})?.block,true);
  assert.equal(check(scratch+'diagnostic.json'),undefined);
  assert.match(check(prefix+'compile-validation.json')?.reason??'',/not allocated/);
  assert.match(check(prefix+'dispatch-other/diagnostic.json')?.reason??'',/not allocated/);
  assert.match(check(prefix+'core-transition-forged.json')?.reason??'',/guarded publication/);
  assert.equal(check('.agents/orchestration/runtime/foreign-evidence/compile-validation.json')?.block,true);
  assert.equal(check(prefix+'implementation-report.json',{...child,
    agent:{...child.agent,name:'tester'}})?.block,true);
  // Re-pin every surrounding pointer so the test reaches the actual immutable
  // allocation comparison instead of merely failing on a stale boundary hash.
  const originalParent=JSON.parse(fs.readFileSync(path.join(f.root,parentRef),'utf8'));
  const originalClaim=JSON.parse(fs.readFileSync(path.join(f.root,claim.ref),'utf8'));
  for(const altered of [
    {...allocate,role:'tester'},
    {...allocate,exact_paths:[...allocate.exact_paths,prefix+'compile-validation.json'].sort()},
    {...allocate,scratch_namespace:prefix+'dispatch-other/'}
  ]) {
    const badBoundary=f.put(f.boundary.ref,{...previous,
      native_owner:hash(Buffer.from(fs.realpathSync.native(f.sessionFile))),artifact_allocation:altered});
    const badClaim=f.put(claim.ref,{...originalClaim,boundary:badBoundary});
    f.state.execution.project_knowledge.outstanding_boundary=badBoundary;
    f.state.execution.project_knowledge.dispatch_claim=badClaim;
    f.put(f.stateRef,f.state);
    f.put(parentRef,{...originalParent,boundary:badBoundary,claim:badClaim});
    assert.match(check(prefix+'implementation-report.json')?.reason??'',/mismatched immutable artifact allocation/);
  }
  f.put(f.boundary.ref,{...previous,
    native_owner:hash(Buffer.from(fs.realpathSync.native(f.sessionFile))),artifact_allocation:allocate});
  f.put(claim.ref,originalClaim);
  f.state.execution.project_knowledge.outstanding_boundary=pinned;
  f.state.execution.project_knowledge.dispatch_claim=claim;
  f.put(f.stateRef,f.state);
  f.put(parentRef,originalParent);
  assert.equal(check(prefix+'implementation-report.json'),undefined);
  f.put(prefix+'implementation-report.json',{});
  execFileSync('git',['add','-f','--',prefix+'implementation-report.json'],{cwd:f.root});
  assert.match(check(prefix+'implementation-report.json')?.reason??'',/ignored and untracked/);
  execFileSync('git',['rm','--cached','-q','--',prefix+'implementation-report.json'],{cwd:f.root});
  fs.writeFileSync(path.join(f.root,'.git/info/exclude'),'');
  assert.match(check(prefix+'implementation-report.json')?.reason??'',/ignored and untracked/);
  f.put(f.boundary.ref,{...previous,artifact_allocation:{...allocate,dispatch_id:'foreign'}});
  assert.equal(check(scratch+'diagnostic.json')?.block,true);
  fs.unlinkSync(path.join(f.root,parentRef));
  assert.equal(check(prefix+'implementation-report.json')?.block,true);
  assert.equal(main(prefix+'decision.json')?.block,true); // no ignored membership
  fs.writeFileSync(path.join(f.root,'.git/info/exclude'),'.agents/orchestration/runtime/\n');
  delete f.state.execution.project_knowledge.dispatch_claim;
  delete f.state.execution.project_knowledge.outstanding_boundary;
  f.put(f.stateRef,f.state);
  assert.equal(main(prefix+'decision.json'),undefined);
});

// Ordinary testers have native admission/start records, but are never delegation parents.
function ordinaryTesterFixture(t, stage, {legacy = false, alterAllocation = a => a} = {}) {
  const f = fixture(t);
  gitIgnoreRuntime(f);
  const prefix = '.agents/orchestration/runtime/' + f.workflow + '-evidence/';
  const did = 'tester-' + stage, token = 'fixture-cycle-' + stage;
  const names = stage === 'PRE_IMPLEMENT_TESTING'
    ? ['base-spec-test-manifest.json', 'pre-test-report.md'] : ['test-report.json'];
  const allocation = alterAllocation({
    contract: 'knowledge-core-dispatch-artifact-allocation/' + (legacy ? 'v1' : 'v2'),
    workflow_id: f.workflow, dispatch_id: did, state: stage, role: 'tester',
    exact_paths: [...names, ...(legacy ? [] : ['cycle-state.json'])].map(n => prefix + n).sort(),
    scratch_namespace: prefix + 'dispatch-' + hash(Buffer.from(did)) + '/'
  });
  f.state.current_state = stage;
  f.state.active_agent = 'tester';
  const decision = f.put(prefix + 'tester-entry.json', {
    contract: 'orchestrator-transition-decision/v1', workflow_id: f.workflow,
    from_state: 'IMPLEMENTATION', to_state: stage, event: 'fixture-ready', guard: 'fixture-guard'
  });
  f.state.history = [{sequence: 1, from_state: 'IMPLEMENTATION', to_state: stage,
    event: 'fixture-ready', guard: 'fixture-guard', ordinary_decision: decision}];
  f.state.execution.dispatch_return = {status: 'waiting', cycle_token: token};
  f.state.execution.stage_clock = {state: stage, returned_at: null};
  const envelope = {workflow_id: f.workflow, current_state: stage, agent: 'tester', cycle_token: token};
  f.put(prefix + 'tester-dispatch-envelope.json', envelope);
  const original = JSON.parse(fs.readFileSync(path.join(f.root, f.boundary.ref), 'utf8'));
  const boundary = f.put(f.boundary.ref, {...original, dispatch_id: did, state: stage, role: 'tester',
    entry_sequence: 1, tester_cycle_token: token, artifact_allocation: allocation,
    native_owner: hash(Buffer.from(fs.realpathSync.native(f.sessionFile)))});
  const k = f.state.execution.project_knowledge;
  k.outstanding_boundary = boundary;
  f.put(f.stateRef, f.state);
  const guard = createCoreTaskGuard((root, workflow, expected, request) => {
    assert.equal(expected, hash(fs.readFileSync(path.join(root, f.stateRef))));
    k.dispatch_claim = JSON.parse(fs.readFileSync(path.join(root, request.ref), 'utf8')).claim;
    f.put(f.stateRef, f.state);
  });
  const event = {toolName: 'task', toolCallId: 'ordinary-tester-call',
    input: {tasks: [{agent: 'tester', task: 'KNOWLEDGE_CORE_BOUNDARY ' + did + ' ' + boundary.sha256}]}};
  assert.equal(guard.before(event, f.ctx), undefined, 'ordinary tester admission');
  const sessionFile = path.join(f.root, 'ordinary-tester.jsonl');
  fs.writeFileSync(sessionFile, '{}\n');
  const native = {parentToolCallId: event.toolCallId, index: 0, agent: 'tester',
    id: 'ordinary-tester', sessionFile};
  const child = {...f.ctx, agent: {kind: 'sub', depth: 1, id: native.id, name: 'tester'},
    sessionManager: {getSessionFile: () => sessionFile}};
  const lifecycle = phase => prefix + 'core-lifecycle-' + boundary.sha256 + '-' + phase + '.json';
  const check = (ref, ctx = child, toolName = 'write') => guard.guardWrite({toolName, input: {path: ref}}, ctx);
  return {...f, k, guard, prefix, boundary, allocation, names, native, child, check, lifecycle, envelope};
}

for (const stage of ['PRE_IMPLEMENT_TESTING', 'TESTING']) {
  test(`tester_guard VP-001 ${stage} ordinary native lifecycle grants only its phase allocation`, t => {
    const f = ordinaryTesterFixture(t, stage);
    const report = f.prefix + f.names.at(-1);
    assert.equal(f.check(report)?.block, true, 'no authority before native start');
    f.guard.lifecycle({...f.native, status: 'started'});
    assert.ok(fs.existsSync(path.join(f.root, f.lifecycle('started'))));
    assert.equal(fs.existsSync(path.join(f.root, f.prefix + 'core-parent-live.json')), false,
      'tester must not acquire delegation-parent authority');
    for (const name of [...f.names, 'cycle-state.json']) {
      for (const tool of ['write', 'edit'])
        assert.equal(f.check(f.prefix + name, f.child, tool), undefined, tool + ' ' + name);
    }
    for (const name of ['raw-return.json', 'stdout.log'])
      assert.equal(f.check(f.allocation.scratch_namespace + name), undefined, 'own scratch ' + name);
    for (const ref of [
      f.prefix + 'raw-return.json', f.prefix + 'stdout.log', f.prefix + 'ordinary-evidence.json',
      f.prefix + (stage === 'TESTING' ? 'pre-test-report.md' : 'test-report.json'),
      f.prefix + 'dispatch-other/stdout.log', '.agents/orchestration/runtime/wf-other-evidence/test-report.json',
      '.agents/orchestration/runtime/wf-other-evidence/dispatch-other/stdout.log',
      f.stateRef, f.bindingRef, LEGACY_BINDING, LEGACY_LEASE,
      f.prefix + 'core-parent-live.json', f.lifecycle('started'), f.prefix + 'core-transition-forged.json'
    ]) assert.equal(f.check(ref)?.block, true, 'refuse ' + ref);
    for (const agent of [
      {...f.child.agent, id: 'foreign'}, {...f.child.agent, name: 'implementer'},
      {...f.child.agent, depth: 2}, {...f.child.agent, depth: 0},
      {...f.child.agent, id: f.child.agent.id + '.nested', parentId: f.child.agent.id, depth: 2}
    ]) assert.equal(f.check(report, {...f.child, agent})?.block, true, JSON.stringify(agent));
    assert.equal(f.check(report, {...f.child, sessionManager: f.ctx.sessionManager})?.block, true,
      'matching child ID cannot substitute another session');
    const baseline = structuredClone(f.state);
    for (const [label, alter] of [
      ['wrong stage', s => {s.current_state = 'IMPLEMENTATION';}],
      ['wrong active role', s => {s.active_agent = 'implementer';}],
      ['changed entry', s => {s.history.push({...s.history[0], sequence: 2});}],
      ['wrong ordinary entry', s => {s.history[0].guard = 'foreign';}],
      ['stale cycle', s => {s.execution.dispatch_return.cycle_token = 'next-cycle';}],
      ['ended stage', s => {s.execution.stage_clock.returned_at = '2026-12-17T00:00:00Z';}],
      ['delivered', s => {s.execution.dispatch_return.last_verdict = 'delivered';}],
      ['not waiting', s => {s.execution.dispatch_return.status = 'received';}],
      ['foreign claim', s => {s.execution.project_knowledge.dispatch_claim =
        f.put(f.prefix + 'foreign-claim.json', {contract: 'knowledge-core-dispatch-claim/v1',
          workflow_id: f.workflow, boundary: f.boundary, dispatch_id: 'other', intent_digest: 'a'.repeat(64)});}],
      ['cleared claim', s => {delete s.execution.project_knowledge.dispatch_claim;}],
      ['cleared boundary', s => {delete s.execution.project_knowledge.outstanding_boundary;}],
      ['terminal workflow', s => {s.current_state = 'DONE'; s.status = 'completed';}]
    ]) {
      const state = structuredClone(baseline);
      alter(state);
      f.put(f.stateRef, state);
      assert.equal(f.check(report)?.block, true, label);
    }
    const rolled = structuredClone(baseline);
    rolled.execution.dispatch_return.cycle_token = 'next-cycle';
    f.put(f.stateRef, rolled);
    f.put(f.prefix + 'tester-dispatch-envelope.json', {...f.envelope, cycle_token: 'next-cycle'});
    assert.equal(f.check(report)?.block, true, 'old started boundary cannot acquire a coherent new cycle');
    f.put(f.stateRef, baseline);
    f.put(f.prefix + 'tester-dispatch-envelope.json', {...f.envelope, cycle_token: 'stale-envelope'});
    assert.equal(f.check(report)?.block, true, 'stale envelope');
    f.put(f.prefix + 'tester-dispatch-envelope.json', f.envelope);
    f.put(f.lifecycle('vetoed'), {contract: 'knowledge-core-native-veto/v1'});
    assert.equal(f.check(report)?.block, true, 'vetoed dispatch');
    fs.unlinkSync(path.join(f.root, f.lifecycle('vetoed')));
    assert.equal(f.check(report), undefined, 'restored live fixture remains authorized');
    f.guard.lifecycle({...f.native, status: 'completed'});
    assert.equal(JSON.parse(fs.readFileSync(path.join(f.root, f.lifecycle('terminal')), 'utf8')).status, 'completed');
    assert.equal(f.check(report)?.block, true, 'completed child loses allocation');
    assert.equal(f.check(f.allocation.scratch_namespace + 'stdout.log')?.block, true, 'terminal scratch');
  });

  test(`tester_guard VP-002 ${stage} retained v1 grants original outputs but never sidecar`, t => {
    const f = ordinaryTesterFixture(t, stage, {legacy: true});
    f.guard.lifecycle({...f.native, status: 'started'});
    for (const name of f.names) assert.equal(f.check(f.prefix + name), undefined, name);
    assert.equal(f.check(f.allocation.scratch_namespace + 'raw-return.json'), undefined);
    assert.match(f.check(f.prefix + 'cycle-state.json')?.reason ?? '', /not allocated/);
  });
}

test('tester_guard VP-002 rejects repinned malformed and expanded allocations', async t => {
  for (const [label, alterAllocation] of [
    ['unknown version', a => ({...a, contract: 'knowledge-core-dispatch-artifact-allocation/v3'})],
    ['v1 with sidecar', a => ({...a, contract: 'knowledge-core-dispatch-artifact-allocation/v1'})],
    ['v2 missing sidecar', a => ({...a, exact_paths: a.exact_paths.filter(p => !p.endsWith('/cycle-state.json'))})],
    ['extra root output', a => ({...a, exact_paths: [...a.exact_paths, '.agents/orchestration/runtime/wf-test-evidence/raw-return.json'].sort()})],
    ['foreign scratch', a => ({...a, scratch_namespace: '.agents/orchestration/runtime/wf-test-evidence/dispatch-other/'})],
    ['wrong dispatch', a => ({...a, dispatch_id: 'foreign'})],
    ['extra key', a => ({...a, authority: true})],
    ['missing allocation', () => null]
  ]) await t.test(label, t => {
    const f = ordinaryTesterFixture(t, 'TESTING', {alterAllocation});
    f.guard.lifecycle({...f.native, status: 'started'});
    assert.match(f.check(f.prefix + 'test-report.json')?.reason ?? '', /immutable artifact allocation/);
  });
});

test('tester_guard VP-002 Python producer and historical reader replay exact v1 and v2 pins', t => {
  const f = fixture(t);
  const script = String.raw`
import copy, hashlib, json, sys
from pathlib import Path
sys.path.insert(0, sys.argv[1])
from knowledge_bootstrap import canonical_bytes
from check_knowledge_targets import canonical_digest, CheckError
from knowledge_core import dispatch_artifact_allocation, matches_artifact_allocation, logical_slot
from knowledge_recovery import historical_stage
root = Path(sys.argv[2])
wf = "wf-test"
prefix = ".agents/orchestration/runtime/" + wf + "-evidence/"
def put(name, value):
    raw = canonical_bytes(value)
    ref = prefix + name
    target = root / ref
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(raw)
    return {"ref": ref, "sha256": hashlib.sha256(raw).hexdigest()}
rows = []
for stage in ("PRE_IMPLEMENT_TESTING", "TESTING"):
    for legacy in (True, False):
        did = "tester-" + stage
        allocation = dispatch_artifact_allocation(wf, did, stage, "tester", legacy=legacy)
        approval = {"status": "approved", "knowledge_approval_ref": "fixture-approved",
                    "approved_verification_scope": ["test.py"]}
        intent = {"approval_ref": "fixture-approved", "planned_paths": ["test.py"],
                  "enabled": False, "staging_schedule": None}
        state = {"workflow_id": wf, "current_state": stage,
                 "history": [{"sequence": 1, "from_state": "IMPLEMENTATION", "to_state": stage}],
                 "execution": {"project_knowledge": {}}, "metadata": {"raw_context": {"agent_outputs": []}}}
        dispatch = put("replay-dispatch.json", {"result_contract": "result-contract/v1",
            "invocation_kind": "workflow", "workflow_id": wf, "current_state": stage,
            "agent": "tester", "dispatch_id": did,
            "mutation_boundary": {"ownership": "test_only", "baseline_required": True, "write_intent": "test_artifacts"}})
        readiness = put("replay-preflight.json", {"reconcile_contract": "knowledge-reconcile/v2",
            "runtime_gate": "knowledge-runtime-gate/v1", "phase": "preflight", "workflow_id": wf,
            "intent_digest": "a"*64, "enabled": False, "findings": [], "staging_schedule": None,
            "staging_amendment": None, "latest_result_sha256": None, "outcome": "not_enabled",
            "transition_authorized": False})
        boundary = {"contract": "knowledge-core-boundary/v1", "workflow_id": wf, "state": stage,
            "role": "tester", "dispatch_id": did, "dispatch": dispatch, "entry_sequence": 1,
            "intent_digest": "a"*64, "slot_id": logical_slot(state, "a"*64),
            "approval_snapshot": approval, "approval_ref": "fixture-approved",
            "scope_digest": canonical_digest(["test.py"]), "ownership": "test_only",
            "allowed_paths": ["test.py"], "preflight": readiness, "artifact_allocation": allocation,
            "intent_provenance": put("replay-provenance.json", {"intent": put("replay-intent.json", intent)})}
        boundary_ref = put("replay-boundary.json", boundary)
        resolution = {"boundary": boundary_ref, "outcome": "not_started"}
        state["execution"]["project_knowledge"]["boundary_history"] = [put("replay-resolution.json", resolution)]
        historical_stage(root, state, intent, boundary, resolution, None)
        rejected = []
        for label, change in (
            ("unknown_version", lambda a: a.update(contract="knowledge-core-dispatch-artifact-allocation/v9")),
            ("version_path_mismatch", lambda a: a.update(contract="knowledge-core-dispatch-artifact-allocation/" + ("v2" if legacy else "v1"))),
            ("expanded", lambda a: a["exact_paths"].append(prefix + "raw-return.json")),
            ("scratch", lambda a: a.update(scratch_namespace=prefix + "dispatch-other/")),
            ("extra_key", lambda a: a.update(authority=True)),
            ("wrong_dispatch", lambda a: a.update(dispatch_id="foreign")),
            ("malformed", lambda a: a.update(exact_paths="test-report.json")),
        ):
            bad = copy.deepcopy(boundary)
            change(bad["artifact_allocation"])
            assert not matches_artifact_allocation(wf, bad), label
            try:
                historical_stage(root, state, intent, bad, resolution, None)
            except CheckError as exc:
                assert "Historical per-dispatch artifact allocation differs" in str(exc), str(exc)
                rejected.append(label)
            else:
                raise AssertionError("historical reader accepted " + label)
        rows.append({"stage": stage, "legacy": legacy, "allocation": allocation, "rejected": rejected})
print(json.dumps(rows))
`;
  const rows = JSON.parse(execFileSync(process.env.PYTHON || 'python',
    ['-B', '-c', script, path.join(REPO_ROOT, '.agents/scripts'), f.root], {encoding: 'utf8'}));
  assert.equal(rows.length, 4);
  for (const {stage, legacy, allocation, rejected} of rows) {
    const prefix = '.agents/orchestration/runtime/wf-test-evidence/', did = 'tester-' + stage;
    const names = stage === 'TESTING' ? ['test-report.json'] : ['base-spec-test-manifest.json', 'pre-test-report.md'];
    assert.deepEqual(allocation, {
      contract: 'knowledge-core-dispatch-artifact-allocation/' + (legacy ? 'v1' : 'v2'),
      workflow_id: 'wf-test', dispatch_id: did, state: stage, role: 'tester',
      exact_paths: [...names, ...(legacy ? [] : ['cycle-state.json'])].map(n => prefix + n).sort(),
      scratch_namespace: prefix + 'dispatch-' + hash(Buffer.from(did)) + '/'
    });
    assert.deepEqual(rejected, ['unknown_version', 'version_path_mismatch', 'expanded', 'scratch', 'extra_key', 'wrong_dispatch', 'malformed']);
  }
});

for (const stage of ['PRE_IMPLEMENT_TESTING', 'TESTING']) {
test(`tester_guard CR-004 ${stage} tokenless unprofiled v1 tester refuses claim before durable publication`, t => {
  const f = fixture(t);
  gitIgnoreRuntime(f);
  const script = String.raw`
import hashlib, json, sys
from contextlib import ExitStack
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0, sys.argv[1])
import knowledge_core as core
from knowledge_activation import publish_update
from knowledge_bootstrap import canonical_bytes
from check_knowledge_targets import CheckError
root = Path(sys.argv[2])
stage = sys.argv[3]
wf = "wf-test"
state_ref = ".agents/orchestration/runtime/" + wf + ".json"
prefix = ".agents/orchestration/runtime/" + wf + "-evidence/"
def put(name, value):
    raw = canonical_bytes(value)
    ref = prefix + name
    (root / ref).write_bytes(raw)
    return {"ref": ref, "sha256": hashlib.sha256(raw).hexdigest()}
put("core-session-binding.json", {"contract": "knowledge-core-session-binding/v1", "workflow_id": wf,
                                "state_ref": state_ref, "workspace": str(root.resolve()), "session_sha256": "a"*64})
state = json.loads((root / state_ref).read_bytes())
state.update(current_state=stage, active_agent="tester",
             approval={"status": "approved", "approved_verification_scope": ["test.py"]})
state["history"] = [{"sequence": 1, "from_state": "IMPLEMENTATION", "to_state": stage}]
token = "cr004-open-current-cycle"
state["execution"]["dispatch_return"] = {"status": "waiting", "cycle_token": token}
state["execution"]["stage_clock"] = {"state": stage, "returned_at": None}
put("tester-dispatch-envelope.json", {"workflow_id": wf, "current_state": stage,
                                    "agent": "tester", "cycle_token": token})
k = state["execution"]["project_knowledge"]
intent = {"enabled": False, "staging_schedule": None, "approval_ref": "fixture-approval",
          "planned_paths": ["test.py"]}
k["intent"] = put("cr004-intent.json", intent)
k["plan_check"] = put("cr004-plan.json", {})
k["results"] = []
dispatch = {"dispatch_id": "tester-retained", "agent": "tester"}
dispatch_ref = put("cr004-dispatch.json", dispatch)
preflight = {"outcome": "not_enabled", "findings": [], "pending": []}
provenance = put("cr004-provenance.json", {"intent": k["intent"]})
allocation = core.dispatch_artifact_allocation(wf, dispatch["dispatch_id"], stage, "tester", legacy=True)
boundary = {"contract": "knowledge-core-boundary/v1", "workflow_id": wf,
    "dispatch_id": dispatch["dispatch_id"], "dispatch": dispatch_ref, "state": stage, "role": "tester",
    "intent_digest": k["intent"]["sha256"], "intent_provenance": provenance, "native_owner": "a"*64,
    "entry_sequence": 1, "slot_id": core.logical_slot(state, k["intent"]["sha256"]),
    "approval_snapshot": state["approval"], "attempt": 1, "staging_slot": None,
    "allowed_paths": ["test.py"], "artifact_allocation": allocation,
    "ownership": "test_only", "approval_ref": intent["approval_ref"],
    "scope_digest": core.canonical_digest(sorted(intent["planned_paths"])),
    "baseline": put("cr004-baseline.json", {}), "preflight": put("cr004-preflight.json", preflight)}
active = put("cr004-boundary.json", boundary)
k["outstanding_boundary"] = active
claim = put("cr004-claim.json", {"contract": core.CLAIM, "workflow_id": wf, "boundary": active,
    "dispatch_id": boundary["dispatch_id"], "intent_digest": boundary["intent_digest"]})
before = canonical_bytes(state)
(root / state_ref).write_bytes(before)
assert "contract_profile" not in k and "tester_cycle_token" not in boundary
assert core.matches_artifact_allocation(wf, boundary)
assert core.require_open_tester(root, state, []) == token
# Only unrelated approval/provenance, dispatch-registry and scope-capture layers are substituted.
# Claim admission, cycle checks, allocation checks, evidence reads and CAS publication stay real.
with ExitStack() as stack:
    substitutes = [
        ("knowledge_activation.candidate", lambda r, s: (s["execution"]["project_knowledge"], wf)),
        ("knowledge_core.context", lambda r, s: (s["execution"]["project_knowledge"], intent, wf)),
        ("knowledge_provenance.check_live", lambda *a: (provenance, "a"*64)),
        ("knowledge_core.dispatch_identity", lambda *a, **kw: (dispatch, "tester", "test_only")),
        ("knowledge_core.reconcile", lambda *a, **kw: preflight),
        ("knowledge_core.trusted_controls", lambda *a: None),
        ("knowledge_core.strict_v6_git_boundary", lambda *a: None),
        ("check_knowledge_targets.baseline_matches", lambda *a: True),
    ]
    for name, replacement in substitutes:
        stack.enter_context(patch(name, replacement))
    refusal = None
    outcome = None
    try:
        outcome = publish_update(root, state_ref, hashlib.sha256(before).hexdigest(),
                                 "claim", {"boundary": active, "claim": claim})["outcome"]
    except CheckError as exc:
        refusal = str(exc)
after = (root / state_ref).read_bytes()
persisted = json.loads(after)["execution"]["project_knowledge"]
assert (root / active["ref"]).read_bytes() == canonical_bytes(boundary)
print(json.dumps({"refusal": refusal, "outcome": outcome, "state_unchanged": after == before,
                  "durable_claim": persisted.get("dispatch_claim")}))
`;
  const result = JSON.parse(execFileSync(process.env.PYTHON || 'python',
    ['-B', '-c', script, path.join(REPO_ROOT, '.agents/scripts'), f.root, stage], {encoding: 'utf8'}));
  assert.ok(result.refusal, 'CR-004 claim wrongly allowed: ' + JSON.stringify(result));
  assert.match(result.refusal, /token|cycle|opened/i, 'refusal must identify missing cycle authority');
  assert.equal(result.state_unchanged, true, 'refused claim must preserve runtime state bytes');
  assert.equal(result.durable_claim, null, 'refused claim must not publish durable dispatch_claim');
});
}

test('tester_guard VP-003 correction retains scoped writes and forbids nested execution without a linked worktree', t => {
  const f = fixture(t);
  gitIgnoreRuntime(f);
  const prefix = '.agents/orchestration/runtime/' + f.workflow + '-evidence/';
  const k = f.state.execution.project_knowledge;
  // The unprofiled fixture uses only an occupant selector, not Harness enrollment or S.
  f.put('.agents/orchestration/runtime/.knowledge-core-worktree-occupant.json', {workflow_id: f.workflow});
  const parentClaim = f.put(prefix + 'parent-claim.json', {contract: 'knowledge-core-dispatch-claim/v1',
    workflow_id: f.workflow, boundary: f.boundary, dispatch_id: 'd1', intent_digest: 'a'.repeat(64)});
  k.dispatch_claim = parentClaim;
  const report = prefix + 'ordinary-return.md';
  const boundary = f.put(prefix + 'correction-boundary.json', {
    contract: 'knowledge-core-correction-boundary/v1', workflow_id: f.workflow,
    parent_boundary: f.boundary, parent_claim: parentClaim, parent_dispatch_id: 'd1',
    dispatch_id: 'd1-c1', index: 1, role: 'implementer', state: 'IMPLEMENTATION',
    intent_digest: 'a'.repeat(64), allowed_paths: [report],
    native_owner: hash(Buffer.from(fs.realpathSync.native(f.sessionFile)))
  });
  k.correction_boundary = boundary;
  f.put(f.stateRef, f.state);
  const guard = createCoreTaskGuard((root, workflow, expected, request, operation) => {
    assert.equal(operation, 'correction-claim');
    k.correction_claim = JSON.parse(fs.readFileSync(path.join(root, request.ref), 'utf8')).claim;
    f.put(f.stateRef, f.state);
  });
  const event = {toolName: 'task', toolCallId: 'correction-call', input: {tasks: [{
    agent: 'implementer', task: 'KNOWLEDGE_CORE_CORRECTION d1 1 ' + boundary.sha256}]}};
  assert.equal(guard.before({...event, input: {tasks: [{
    ...event.input.tasks[0], agent: 'tester'}]}}, f.ctx)?.block, true, 'wrong correction role');
  assert.equal(guard.before(event, f.ctx, {commit: false}), undefined);
  assert.equal(guard.before(event, f.ctx), undefined);
  assert.equal(guard.before(event, f.ctx)?.block, true, 'correction cannot be claimed twice');
  const sessionFile = path.join(f.root, 'correction.jsonl');
  fs.writeFileSync(sessionFile, '{}\n');
  const native = {parentToolCallId: event.toolCallId, index: 0, agent: 'implementer', id: 'correction-child', sessionFile};
  guard.lifecycle({...native, status: 'started'});
  const child = {...f.ctx, agent: {kind: 'sub', depth: 1, id: native.id, name: 'implementer'},
    sessionManager: {getSessionFile: () => sessionFile}};
  assert.equal(guard.guardWrite({toolName: 'write', input: {path: report}}, child), undefined);
  assert.equal(guard.guardWrite({toolName: 'edit', input: {path: 'src/a.py'}}, child)?.block, true);
  assert.equal(guard.guardWrite({toolName: 'bash', input: {command: 'echo forbidden'}}, child)?.block, true);
  assert.equal(guard.before({toolName: 'task', input: {agent: 'thinker', task: 'nested'}}, child)?.block, true);
  const terminalFile = path.join(f.root, prefix + 'core-lifecycle-' + boundary.sha256 + '-terminal.json');
  const warnings = quiet(() => guard.lifecycle({...native, id: 'foreign-child', status: 'completed'}));
  assert.ok(warnings.some(w => w.includes('terminal child differs')));
  assert.equal(fs.existsSync(terminalFile), false, 'foreign completion cannot terminate correction');
  guard.lifecycle({...native, status: 'completed'});
  const terminal = fs.readFileSync(terminalFile);
  assert.equal(JSON.parse(terminal).status, 'completed');
  delete k.correction_boundary;
  delete k.correction_claim;
  f.put(f.stateRef, f.state);
  const restarted = createCoreTaskGuard();
  restarted.attach(f.ctx);
  const listing = fs.readdirSync(path.join(f.root, prefix)).sort();
  restarted.lifecycle({...native, status: 'started'});
  restarted.lifecycle({...native, status: 'completed'});
  assert.deepEqual(fs.readdirSync(path.join(f.root, prefix)).sort(), listing, 'settled correction replay adds no evidence');
  assert.deepEqual(fs.readFileSync(terminalFile), terminal);
  assert.deepEqual(JSON.parse(fs.readFileSync(path.join(f.root, f.stateRef), 'utf8'))
    .execution.project_knowledge.dispatch_claim, parentClaim);
});

test('W01b durable stop fence refuses task claim and protected direct writes', t => {
  const f=fixture(t),guard=createCoreTaskGuard(()=>assert.fail('stop must prevent claim'));
  guard.bind(f.workflow,f.ctx);
  const ref='.agents/orchestration/runtime/'+f.workflow+'-evidence/core-stop-fence-'+hash(f.workflow)+'.json';
  f.put(ref,{contract:'knowledge-core-stop-fence/v1',workflow_id:f.workflow});
  assert.match(guard.before(f.event,f.ctx,{commit:false})?.reason??'',/durable stop fence/);
  assert.match(guard.before(f.event,f.ctx)?.reason??'',/durable stop fence/);
  assert.match(guard.guardWrite({toolName:'edit',input:{path:ref}},f.ctx)?.reason??'',/guarded publication/);
  assert.match(guard.guardWrite({toolName:'write',input:{path:'src/a.py'}},f.ctx)?.reason??'',/durable stop fence/);
});

test('VP-008 bind is refused while the session file is unavailable', t => {
  const f = fixture(t), guard = createCoreTaskGuard();
  fs.unlinkSync(f.sessionFile);
  assert.throws(() => guard.bind(f.workflow, f.ctx), /session file unavailable/);
});

test('VP-009 appended bytes, a retargeted path and a restart follow the canonical-path identity', async t => {
  const f = fixture(t), guard = createCoreTaskGuard();
  guard.bind(f.workflow, f.ctx);
  const protectedWrite = g => g.guardWrite({toolName:'write', input:{path:f.stateRef}}, f.ctx);
  await t.test('appended bytes keep owner protection', () => {
    fs.appendFileSync(f.sessionFile, '{}\n');
    assert.equal(protectedWrite(guard)?.block, true);
  });
  await t.test('restart without rebind is unselected and release stays fail-closed', () => {
    const restarted = createCoreTaskGuard();
    assert.equal(restarted.before(f.event, f.ctx)?.block, true);
    assert.throws(() => restarted.release(f.workflow, f.ctx));
  });
  await t.test('a retargeted session path is a different session and release is refused', t2 => {
    const other = path.join(f.root, 'other.jsonl');
    fs.writeFileSync(other, '{}\n');
    fs.unlinkSync(f.sessionFile);
    try { fs.symlinkSync(other, f.sessionFile); } catch { return t2.skip('symlink creation unavailable on this host'); }
    assert.throws(() => guard.release(f.workflow, f.ctx), /select the workflow before release/);
  });
});

test('VP-009 selected session remains fail-closed while its file is missing', async t => {
  const f = fixture(t), guard = createCoreTaskGuard();
  guard.bind(f.workflow, f.ctx);
  fs.unlinkSync(f.sessionFile);
  await t.test('unprotected source edit remains allowed', () => {
    assert.equal(guard.guardWrite({toolName:'edit', input:{path:'src/a.py'}}, f.ctx), undefined);
  });
  await t.test('protected write is refused', () => {
    const verdict = guard.guardWrite({toolName:'write', input:{path:f.stateRef}}, f.ctx);
    assert.equal(verdict?.block, true);
  });
  await t.test('implementer task is refused with identity diagnostic', () => {
    const verdict = guard.before(f.event, f.ctx);
    assert.equal(verdict?.block, true);
    assert.match(verdict.reason, /selected session identity unavailable/);
  });
  await t.test('release is refused', () => assert.throws(() => guard.release(f.workflow, f.ctx)));
  fs.writeFileSync(f.sessionFile, '{}\n');
  await t.test('restored identity retains owner protection', () => {
    assert.equal(guard.guardWrite({toolName:'write', input:{path:f.stateRef}}, f.ctx)?.block, true);
  });
});

test('native started parent permits scoped nested delegation and records a delegated-writer receipt',t=>{
  const f=fixture(t);
  execFileSync('git',['init','-q'],{cwd:f.root});
  fs.writeFileSync(path.join(f.root,'.git/info/exclude'),'.agents/orchestration/runtime/\n');
  const guard=createCoreTaskGuard((root,workflow,expected,request)=>{
    f.state.execution.project_knowledge.dispatch_claim=JSON.parse(fs.readFileSync(path.join(root,request.ref),'utf8')).claim;
    f.put(f.stateRef,f.state);
  });
  assert.equal(guard.before(f.event,f.ctx),undefined);
  const sessionFile=path.join(f.root,'parent.jsonl');fs.writeFileSync(sessionFile,'{}\n');
  const agent={kind:'sub',depth:1,name:'implementer',id:'actual-parent'};
  const ctx={...f.ctx,agent,sessionManager:{getSessionFile:()=>sessionFile}};
  const nested={toolName:'task',toolCallId:'nested-call',input:{tasks:[{agent:'worker'}]}};
  const started={parentToolCallId:'call-1',index:0,agent:'implementer',id:agent.id,sessionFile,status:'started'};
  const parentFile=path.join(f.root,'.agents/orchestration/runtime/'+f.workflow+'-evidence/core-parent-live.json');
  const readParent=()=>fs.existsSync(parentFile)?JSON.parse(fs.readFileSync(parentFile,'utf8')):null;
  guard.lifecycle({...started,parentToolCallId:'foreign'});
  assert.equal(readParent(),null);
  guard.lifecycle(started);
  assert.equal(readParent().id,agent.id);
  assert.equal(guard.before(nested,ctx),undefined);
  const envelope={delegation_id:'worker1',parent:{id:agent.id,role:agent.name},child:{role:'worker'},runtime_state_ref:f.stateRef,
    mutation_boundary:{write_intent:'production',ownership:'approved_production',baseline_required:true,
      workspace_baseline_ref:'.agents/orchestration/runtime/wf-test-evidence/baseline.json',allowed_paths:['src/a.py']}};
  assert.equal(coreNestedReason(f.root,agent,sessionFile,envelope),undefined);
  assert.match(coreNestedReason(f.root,agent,sessionFile,{...envelope,mutation_boundary:{...envelope.mutation_boundary,allowed_paths:['src/other.py']}}),/not inside/);
  const child={kind:'sub',depth:2,id:'actual-parent.worker1',parentId:agent.id,name:'worker'};
  assert.equal(reserveCoreWriter(f.root,agent,sessionFile,envelope,child.id,'nested-call'),true);
  assert.equal(coreNestedReason(f.root,child,null,envelope),undefined);
  assert.equal(guard.guardWrite({toolName:'write',input:{path:f.stateRef}},ctx).block,true);
  assert.equal(guard.guardWrite({toolName:'edit',input:{path:'src/a.py'}},{...ctx,agent:child}),undefined);
  guard.lifecycle({...started,status:'completed'});
  assert.equal(readParent(),null);
  const terminal={agent:'worker',id:child.id,parentToolCallId:'nested-call',status:'completed'};
  assert.equal(releaseCoreWriter(f.root,{...terminal,parentToolCallId:'foreign'}),false);
  const markerRef='.agents/orchestration/runtime/'+f.workflow+'-evidence/core-writer-'+hash(Buffer.from(child.id))+'.json';
  const markerHash=hash(fs.readFileSync(path.join(f.root,markerRef)));
  assert.equal(releaseCoreWriter(f.root,terminal),true);
  const receiptRef='.agents/orchestration/runtime/'+f.workflow+'-evidence/core-writer-terminal-'+markerHash+'.json';
  const receipt=JSON.parse(fs.readFileSync(path.join(f.root,receiptRef),'utf8'));
  assert.equal(receipt.status,'completed');
  assert.equal(receipt.marker.sha256,markerHash);
  assert.equal(receipt.reservation.child_id,child.id);
});

test('synchronous admission veto after durable claim records positive no-start evidence',t=>{
  const f=fixture(t);
  execFileSync('git',['init','-q'],{cwd:f.root});
  fs.writeFileSync(path.join(f.root,'.git/info/exclude'),'.agents/orchestration/runtime/\n');
  const guard=createCoreTaskGuard((root,workflow,expected,request)=>{
    f.state.execution.project_knowledge.dispatch_claim=JSON.parse(fs.readFileSync(path.join(root,request.ref),'utf8')).claim;
    f.put(f.stateRef,f.state);
    throw new Error('simulated publication reply failure');
  });
  assert.equal(guard.before(f.event,f.ctx).block,true);
  const prefix='.agents/orchestration/runtime/'+f.workflow+'-evidence/core-lifecycle-'+f.boundary.sha256;
  const veto=JSON.parse(fs.readFileSync(path.join(f.root,prefix+'-vetoed.json'),'utf8'));
  assert.deepEqual(veto.claim,f.state.execution.project_knowledge.dispatch_claim);
  assert.equal(veto.tool_call_id,'call-1');
  assert.equal(fs.existsSync(path.join(f.root,prefix+'-admitted.json')),false);
  assert.equal(guard.before(f.event,f.ctx).block,true);
});

test('unprofiled guard refuses retry accounting before claim', t => {
  const f=fixture(t);
  const k=f.state.execution.project_knowledge;
  const guard=createCoreTaskGuard(()=>{throw Error('must not claim invalid profile');});
  k.retry_policy={contract:'knowledge-core-retry-policy/v2',workflow_id:f.workflow,
    workflow_name:f.state.workflow_name,knowledge_policy:k.policy,effective:{max_execution_attempts:2}};
  f.put(f.stateRef,f.state);
  assert.equal(guard.before(f.event,f.ctx,{commit:false}).block,true);
});

const SUPPORT_TASK = {agent:'req_analyzer', task:'analysis'};
function freshSupport(f) {
  fs.unlinkSync(path.join(f.root,f.bindingRef));
  f.state.current_state='QUICK_ANALYSIS';
  f.state.active_agent='req_analyzer';
  delete f.state.execution.project_knowledge.intent;
  delete f.state.execution.project_knowledge.outstanding_boundary;
  f.put(f.stateRef,f.state);
}

test('workflow-scoped keyless binding has no key pin and admits support role without recovery authority', t=>{
  const f=fixture(t);
  gitIgnoreRuntime(f);
  freshSupport(f);
  const saved=process.env.KNOWLEDGE_CORE_RECOVERY_PUBLIC_KEY;
  delete process.env.KNOWLEDGE_CORE_RECOVERY_PUBLIC_KEY;
  t.after(()=>{ if(saved!==undefined) process.env.KNOWLEDGE_CORE_RECOVERY_PUBLIC_KEY=saved; });
  const guard=createCoreTaskGuard(()=>assert.fail('must not claim'),()=>{},root=>path.join(root,f.bindingRef));
  assert.equal(guard.bind(f.workflow,f.ctx).status,'bound');
  const bound=JSON.parse(fs.readFileSync(path.join(f.root,f.bindingRef),'utf8'));
  assert.equal(bound.recovery_public_key_sha256,undefined);
  assert.equal(guard.before({...f.event,input:SUPPORT_TASK},f.ctx),undefined);
  assert.equal(JSON.parse(fs.readFileSync(path.join(f.root,f.stateRef),'utf8')).execution.project_knowledge.recovery_authority,undefined);
});

test('workflow-scoped keyed binding pins the key digest', t=>{
  const f=fixture(t);
  gitIgnoreRuntime(f);
  freshSupport(f);
  const publicKey=crypto.generateKeyPairSync('ed25519').publicKey.export({format:'der',type:'spki'}).toString('base64');
  const saved=process.env.KNOWLEDGE_CORE_RECOVERY_PUBLIC_KEY;
  process.env.KNOWLEDGE_CORE_RECOVERY_PUBLIC_KEY=publicKey;
  t.after(()=>{ if(saved===undefined) delete process.env.KNOWLEDGE_CORE_RECOVERY_PUBLIC_KEY; else process.env.KNOWLEDGE_CORE_RECOVERY_PUBLIC_KEY=saved; });
  const guard=createCoreTaskGuard(()=>assert.fail('must not claim'),()=>{},root=>path.join(root,f.bindingRef));
  assert.equal(guard.bind(f.workflow,f.ctx).status,'bound');
  const bound=JSON.parse(fs.readFileSync(path.join(f.root,f.bindingRef),'utf8'));
  assert.equal(bound.recovery_public_key_sha256,hash(Buffer.from(publicKey,'utf8')));
});

test('operator recovery command and records are agent-refused but compile-only call is not', t=>{
  const f=fixture(t);
  const guard=createCoreTaskGuard();
  guard.bind(f.workflow,f.ctx);
  const bash=command=>guard.guardWrite({toolName:'bash',input:{command}},f.ctx);
  for(const sub of ['recover','commit'])
    assert.equal(bash('python .agents/scripts/knowledge_operator_recovery.py '+sub+' --root . --workflow '+f.workflow)?.block,true,sub+' must be refused');
  assert.equal(bash('python -m py_compile .agents/scripts/knowledge_operator_recovery.py'),undefined);
  const record='.agents/orchestration/runtime/'+f.workflow+'-evidence/core-operator-retirement-'+'a'.repeat(64)+'.json';
  assert.equal(guard.guardWrite({toolName:'write',input:{path:record}},f.ctx)?.block,true);
});

test('shared_checkout: unselected and detached mains cannot write workflow authority but may edit source', async t => {
  for (const mode of ['unselected', 'detached']) {
    const f=fixture(t);
    gitIgnoreRuntime(f);
    const sessionFile=path.join(f.root,'unselected-main.jsonl');
    fs.writeFileSync(sessionFile,'{}\n');
    const ctx=mode==='detached'?f.ctx:{...f.ctx,sessionManager:{getSessionFile:()=>sessionFile}};
    if(mode==='detached') {
      const original=createCoreTaskGuard();
      const proof=original.detachProof(f.workflow,f.ctx);
      publishSelection(f.root,f.sessionFile,f.workflow,'detach',[proof],null);
    }
    const lifecycle=f.put('.agents/orchestration/runtime/'+f.workflow+'-evidence/core-lifecycle-'+f.boundary.sha256+'-started.json',
      {contract:'knowledge-core-native-start/v1',child_id:'retained-child'});
    const guard=createCoreTaskGuard(()=>assert.fail('unselected caller cannot claim'));
    assert.equal(guard.guardWrite({toolName:'edit',input:{path:'src/unrelated.py'}},ctx),undefined);
    for(const ref of [f.stateRef,f.bindingRef,lifecycle.ref]) await t.test(mode+' '+path.basename(ref),()=>{
      const before=fs.readFileSync(path.join(f.root,ref));
      const verdict=guard.guardWrite({toolName:'write',input:{path:ref}},ctx);
      assert.equal(verdict?.block,true,ref);
      assert.match(verdict.reason,/protected runtime write refused|guarded publication/);
      assert.deepEqual(fs.readFileSync(path.join(f.root,ref)),before);
    });
  }
});

test('bind_takeover: active correction children stay scoped after restart without their original attachment', async t => {
  const f=fixture(t);
  gitIgnoreRuntime(f);
  const prefix='.agents/orchestration/runtime/'+f.workflow+'-evidence/',k=f.state.execution.project_knowledge;
  const parentClaim=f.put(prefix+'restart-parent-claim.json',{contract:'knowledge-core-dispatch-claim/v1',
    workflow_id:f.workflow,boundary:f.boundary,dispatch_id:'d1',intent_digest:'a'.repeat(64)});
  k.dispatch_claim=parentClaim;
  const report=prefix+'restart-return.md';
  const boundary=f.put(prefix+'restart-correction-boundary.json',{
    contract:'knowledge-core-correction-boundary/v1',workflow_id:f.workflow,parent_boundary:f.boundary,
    parent_claim:parentClaim,parent_dispatch_id:'d1',dispatch_id:'d1-c1',index:1,role:'implementer',
    state:'IMPLEMENTATION',intent_digest:'a'.repeat(64),allowed_paths:[report],
    native_owner:hash(Buffer.from(fs.realpathSync.native(f.sessionFile)))});
  k.correction_boundary=boundary;
  f.put(f.stateRef,f.state);
  const initial=createCoreTaskGuard((root,workflow,expected,request)=>{
    k.correction_claim=JSON.parse(fs.readFileSync(path.join(root,request.ref),'utf8')).claim;
    f.put(f.stateRef,f.state);
  });
  const event={toolName:'task',toolCallId:'restart-correction',input:{tasks:[{
    agent:'implementer',task:'KNOWLEDGE_CORE_CORRECTION d1 1 '+boundary.sha256}]}};
  assert.equal(initial.before(event,f.ctx),undefined);
  const sessionFile=path.join(f.root,'restart-correction.jsonl');
  fs.writeFileSync(sessionFile,'{}\n');
  initial.lifecycle({parentToolCallId:event.toolCallId,index:0,agent:'implementer',
    id:'restart-correction-child',sessionFile,status:'started'});
  const child={...f.ctx,agent:{kind:'sub',depth:1,id:'restart-correction-child',name:'implementer'},
    sessionManager:{getSessionFile:()=>sessionFile}};
  const otherWorkflow='wf-correction-independent',runtime='.agents/orchestration/runtime/';
  const otherSession=path.join(f.root,'other-workflow-main.jsonl');
  fs.writeFileSync(otherSession,'{}\n');
  const otherState=structuredClone(f.state);
  otherState.workflow_id=otherWorkflow;
  delete otherState.history;
  otherState.execution.project_knowledge={mode:'knowledge-v2',adoption_ref:'workflow-definition:6/default-knowledge-v2',
    policy:f.put(runtime+otherWorkflow+'-evidence/knowledge-policy.json',{fixture:true})};
  f.put(runtime+otherWorkflow+'.json',otherState);
  f.put(runtime+otherWorkflow+'-evidence/core-session-binding.json',{
    contract:'knowledge-core-session-binding/v1',workflow_id:otherWorkflow,state_ref:runtime+otherWorkflow+'.json',
    workspace:fs.realpathSync(f.root),session_sha256:hash(Buffer.from(fs.realpathSync.native(otherSession)))});
  const otherContext={...f.ctx,sessionManager:{getSessionFile:()=>otherSession}};
  for(const mode of ['unattached','other workflow','original owner']) {
    const restarted=createCoreTaskGuard(()=>assert.fail('nested correction cannot claim'));
    if(mode==='other workflow') restarted.attach(otherContext);
    if(mode==='original owner') restarted.attach(f.ctx);
    await t.test(mode+' canonical artifact authority',()=>{
      const verdict=restarted.guardWrite({toolName:'write',input:{path:report}},child);
      if(mode==='original owner') assert.equal(verdict,undefined);
      else {
        assert.equal(verdict?.block,true);
        assert.match(verdict.reason,/correction.*selected parent/i);
      }
    });
    for(const operation of ['exec','outside write','nested task']) await t.test(mode+' '+operation,()=>{
      const verdict=operation==='nested task'
        ?restarted.before({toolName:'task',input:{agent:'thinker',task:'nested read-only escape'}},child)
        :restarted.guardWrite(operation==='exec'
          ?{toolName:'bash',input:{command:'echo forbidden'}}
          :{toolName:'edit',input:{path:'src/outside-correction.py'}},child);
      assert.equal(verdict?.block,true,mode+' '+operation);
      assert.match(verdict.reason,/correction/i);
    });
  }
  const missing={...child,sessionManager:{getSessionFile:()=>undefined}};
  assert.equal(createCoreTaskGuard().guardWrite({toolName:'bash',input:{command:'echo forbidden'}},missing)?.block,true);
});

const EXACT_FOREIGN = 'Knowledge core candidate: foreign or retired owner; use knowledge_core_bind from an eligible main session';

test('shared_checkout: two live workflows bind distinct actual main sessions in one checkout', t=>{
  const {linked,owner,foreign,f,put}=occupiedLinkedFixture(t);
  const other='wf-independent',dir='.agents/orchestration/runtime/';
  const state=structuredClone(f.state);
  state.workflow_id=other;
  state.execution.project_knowledge={mode:'knowledge-v2',adoption_ref:'workflow-definition:6/default-knowledge-v2',
    policy:put(dir+other+'-evidence/knowledge-policy.json',{fixture:true})};
  delete state.history;
  put(dir+other+'.json',state);
  put(dir+other+'-evidence/core-session-binding.json',{
    contract:'knowledge-core-session-binding/v1',workflow_id:other,state_ref:dir+other+'.json',
    workspace:fs.realpathSync(linked),session_sha256:hash(Buffer.from(fs.realpathSync.native(foreign.sessionManager.getSessionFile())))
  });
  const first=createCoreTaskGuard(),second=createCoreTaskGuard();
  assert.equal(first.bind(f.workflow,owner).status,'bound');
  assert.equal(second.bind(other,foreign).status,'bound');
  assert.equal(first.before(f.event,owner,{commit:false}),undefined);
  assert.equal(second.guardWrite({toolName:'edit',input:{path:'independent.txt'}},foreign),undefined);
  assert.throws(()=>first.bind(other,owner),/session_bound_to_other_workflow/);
});

test('shared_checkout: stale malformed and absent checkout controls do not veto bound task or write admission',t=>{
  const {linked,owner,f}=occupiedLinkedFixture(t);
  const guard=createCoreTaskGuard(()=>assert.fail('dry run must not claim'));
  guard.bind(f.workflow,owner);
  const refs=['.agents/orchestration/runtime/.knowledge-core-worktree-occupant.json',LEGACY_LEASE,
    f.state.execution.project_knowledge.worktree_identity.ref];
  for(const raw of [null,'{','{"workflow_id":"foreign"}']) {
    for(const ref of refs) {
      const target=path.join(linked,ref);
      if(raw===null) fs.rmSync(target,{force:true}); else fs.writeFileSync(target,raw);
    }
    assert.equal(guard.before(f.event,owner,{commit:false}),undefined);
    assert.equal(guard.guardWrite({toolName:'edit',input:{path:'src/a.py'}},owner),undefined);
    for(const ref of refs) {
      const target=path.join(linked,ref);
      assert.equal(fs.existsSync(target)?fs.readFileSync(target,'utf8'):null,raw);
    }
  }
});

test('shared_checkout: unselected foreign session cannot claim another workflow but may edit independently', t => {
  const {linked, foreign, f} = occupiedLinkedFixture(t);
  const guard = createCoreTaskGuard(() => assert.fail('must not claim'));
  const before = fs.readFileSync(path.join(linked, f.stateRef));
  assert.equal(guard.guardWrite({toolName:'edit', input:{path:path.join(linked,'src/a.py')}}, foreign), undefined);
  const marked = {toolName:'task', toolCallId:'foreign-call',
    input:{tasks:[{agent:'implementer', task:'Assignment\nKNOWLEDGE_CORE_BOUNDARY d1 '+f.boundary.sha256}]}};
  assert.equal(guard.before(marked, foreign, {commit:false})?.block, true);
  assert.equal(guard.before(marked, foreign)?.block, true);
  assert.deepEqual(fs.readFileSync(path.join(linked, f.stateRef)), before);
});

test('VP-011 owner transfer admits the effective owner and refuses the retired session', t => {
  const f = enrolledFixture(t);
  const runner = claimRunnerFor(f);
  const guard = createCoreTaskGuard(runner);
  assert.equal(guard.bind(f.workflow, f.original).status, 'bound');
  const transfer = runFixture('transfer', {root:f.root, workflow:f.workflow, nextSession:f.nextSession});
  assert.equal(transfer.rc, 0);
  assert.equal(transfer.transfers, 1);
  assert.equal(guard.bind(f.workflow, f.next).status, 'bound');
  const state = f.readState();
  const pointer = state.execution.project_knowledge.outstanding_boundary;
  assert.equal(pointer.sha256, transfer.pointer.sha256);
  assert.equal(guard.guardWrite({toolName:'bash', input:{command:'true'}}, f.next), undefined);
  const ownerEvent = markedEvent(f, pointer, 'owner-call');
  assert.equal(guard.before(ownerEvent, f.next, {commit:false}), undefined);
  assert.equal(runner.count(), 0);
  assert.equal(guard.before(ownerEvent, f.next), undefined);
  assert.equal(runner.count(), 1);
  assert.equal(guard.guardWrite({toolName:'bash', input:{command:'true'}}, f.original)?.reason, EXACT_FOREIGN);
  const retired = guard.before(markedEvent(f, pointer, 'retired-call'), f.original);
  assert.equal(retired?.block, true);
  assert.equal(retired.reason, EXACT_FOREIGN);
});

test('one unselected event reconstructs the effective transferred owner', t => {
  const f=enrolledFixture(t);
  const transfer=runFixture('transfer',{root:f.root,workflow:f.workflow,nextSession:f.nextSession});
  assert.equal(transfer.rc,0);
  const guard=createCoreTaskGuard();
  const event={toolName:'task',toolCallId:'reconstruct',input:{agent:'req_analyzer',task:'ordinary'}};
  const write=guard.guardWrite(event,f.next);
  const dry=guard.before(event,f.next,{commit:false});
  const commit=guard.before(event,f.next);
  const observed={write,dry,commit};
  assert.equal(observed.write,undefined);
  assert.equal(observed.dry?.block,true);
  assert.equal(observed.commit?.block,true);
});

test('shared_checkout: one task event admits the effective owner without checkout verification', t => {
  const plain = occupiedLinkedFixture(t);
  const plainRunner = claimRunnerFor(plain.f);
  const plainGuard = createCoreTaskGuard(plainRunner);
  plainGuard.bind(plain.f.workflow, plain.owner);
  const w = countSpawns(() => ({write: plainGuard.guardWrite(plain.f.event, plain.owner)}));
  const d = countSpawns(() => ({dry: plainGuard.before(plain.f.event, plain.owner, {commit:false})}));
  const c = countSpawns(() => ({commit: plainGuard.before(plain.f.event, plain.owner)}));
  const plainCounts = {write:w.write, dry:d.dry, commit:c.commit,
    counts:{git:w.counts.git+d.counts.git+c.counts.git, python:w.counts.python+d.counts.python+c.counts.python}};
  assert.equal(plainCounts.write, undefined);
  assert.equal(plainCounts.dry, undefined);
  assert.equal(plainCounts.commit, undefined);
  assert.equal(plainCounts.counts.python, 0);
  assert.equal(plainRunner.count(), 1);

  const f = enrolledFixture(t);
  const runner = claimRunnerFor(f);
  const guard = createCoreTaskGuard(runner);
  guard.bind(f.workflow, f.original);
  const transfer = runFixture('transfer', {root:f.root, workflow:f.workflow, nextSession:f.nextSession});
  assert.equal(transfer.rc, 0);
  guard.bind(f.workflow, f.next);
  const pointer = f.readState().execution.project_knowledge.outstanding_boundary;
  const event = markedEvent(f, pointer, 'enrolled-call');
  const counts = countSpawns(() => {
    const write = guard.guardWrite(event, f.next);
    const dry = guard.before(event, f.next, {commit:false});
    const commit = guard.before(event, f.next);
    return {write, dry, commit};
  });
  assert.equal(counts.write, undefined);
  assert.equal(counts.dry, undefined);
  assert.equal(counts.commit, undefined);
  assert.equal(runner.count(), 1);
});

test('malformed lineage fails closed with valid binding in a fresh process', async t => {
  const moduleUrl=new URL('../scripts/knowledge-core-task-guard.mjs',import.meta.url).href;
  const script=`import {createCoreTaskGuard} from ${JSON.stringify(moduleUrl)};
    const [root,session,marker]=process.argv.slice(1);
    const ctx={cwd:root,agent:{kind:'main'},sessionManager:{getSessionFile:()=>session}};
    const guard=createCoreTaskGuard();
    const attempt=fn=>{try {const result=fn();return {blocked:result?.block===true,reason:result?.reason??null};}
      catch(e){return {blocked:true,reason:e.message};}};
    const reconstruction=attempt(()=>guard.bind('wf-other',ctx));
    const task=attempt(()=>guard.before({toolName:'task',toolCallId:'fresh',
      input:{tasks:[{agent:'implementer',task:marker}]}},ctx,{commit:false}));
    const write=attempt(()=>guard.guardWrite({toolName:'write',input:{path:'src/a.py'}},ctx));
    console.log(JSON.stringify({reconstruction,task,write}));`;
  const variants=[
    ['transfers object',{owner_transfers:{}}],
    ['transfers null',{owner_transfers:null}],
    ['transfers string',{owner_transfers:'x'}],
    ['transfers malformed pointer',{owner_transfers:[{}]}],
    ['transfers outside',{owner_transfers:[{ref:'outside/x',sha256:'a'.repeat(64)}]}],
    ['authority null',{recovery_authority:null}],
    ['authority object',{recovery_authority:{}}],
    ['authority malformed pointer',{recovery_authority:{ref:'x',sha256:'bad'}}]
  ];
  for(const [name,lineage] of variants) await t.test(name, t=>{
    const f=fixture(t);
    gitIgnoreRuntime(f);
    Object.assign(f.state.execution.project_knowledge,lineage);
    f.put(f.stateRef,f.state);
    const marker=f.event.input.tasks[0].task;
    const result=JSON.parse(execFileSync(process.execPath,
      ['--input-type=module','-e',script,f.root,f.sessionFile,marker],{encoding:'utf8'}));
    for(const surface of ['reconstruction','task','write']) {
      assert.equal(result[surface].blocked,true,`${name} ${surface}: ${JSON.stringify(result[surface])}`);
      assert.match(result[surface].reason,/invalid (owner transfer|recovery authority) lineage/,`${name} ${surface}`);
    }
  });
});

test('foreign binding reconstruction preserves malformed lineage errors', async t => {
  const moduleUrl=new URL('../scripts/knowledge-core-task-guard.mjs',import.meta.url).href;
  const script=`import {createCoreTaskGuard} from ${JSON.stringify(moduleUrl)};
    const [root,session]=process.argv.slice(1);
    const ctx={cwd:root,agent:{kind:'main'},sessionManager:{getSessionFile:()=>session}};
    try {
      const r=createCoreTaskGuard().before({toolName:'task',toolCallId:'foreign',
        input:{agent:'implementer',task:'ordinary'}},ctx);
      console.log(JSON.stringify({blocked:r?.block===true,reason:r?.reason??null}));
    } catch(e) { console.log(JSON.stringify({blocked:true,reason:e.message})); }`;
  const prefix='.agents/orchestration/runtime/wf-test-evidence/';
  const pointer={ref:prefix+'authority.json',sha256:'a'.repeat(64)};
  const cases=[
    ['authority null',{recovery_authority:null},'invalid recovery authority lineage'],
    ['authority zero',{recovery_authority:0},'invalid recovery authority lineage'],
    ['authority empty',{recovery_authority:''},'invalid recovery authority lineage'],
    ['authority false',{recovery_authority:false},'invalid recovery authority lineage'],
    ['transfers null',{owner_transfers:null},'invalid owner transfer lineage'],
    ['transfers zero',{owner_transfers:0},'invalid owner transfer lineage'],
    ['transfer null',{owner_transfers:[null]},'invalid owner transfer lineage'],
    ['transfer outside',{owner_transfers:[{ref:'outside/file',sha256:'a'.repeat(64)}]},'invalid owner transfer lineage'],
    ['transfer bad digest',{owner_transfers:[{ref:prefix+'transfer.json',sha256:'bad'}]},'invalid owner transfer lineage'],
    ['knowledge empty','', 'invalid project knowledge'],
    ['knowledge zero',0, 'invalid project knowledge'],
    ['empty lineage',{owner_transfers:[]},null],
    ['valid authority',{recovery_authority:pointer},'advisor_fresh_enrollment_unverified'],
    ['valid transfer',{owner_transfers:[pointer]},'advisor_fresh_enrollment_unverified']
  ];
  for(const [name,lineage,reason] of cases) await t.test(name, t => {
    const f=fixture(t);
    const binding=JSON.parse(fs.readFileSync(path.join(f.root,f.bindingRef),'utf8'));
    f.put(f.bindingRef,{...binding,session_sha256:'f'.repeat(64)});
    f.state.execution.project_knowledge=typeof lineage==='object' && lineage!==null
      ? {...f.state.execution.project_knowledge,...lineage} : lineage;
    f.state.execution.advisor_reconciliation={completion_profile:'advisor-completion/v1'};
    f.put(f.stateRef,f.state);
    const result=JSON.parse(execFileSync(process.execPath,
      ['--input-type=module','-e',script,f.root,f.sessionFile],{encoding:'utf8'}));
    assert.equal(result.blocked,reason!==null,JSON.stringify(result));
    if(reason!==null) assert.match(result.reason,new RegExp(reason));
    else assert.equal(result.reason,null);
  });
});

test('same event revalidates each retained owner evidence dependency', async t=>{
  for(const piece of ['authority','trust-choice','retirement','state snapshot','transfer']) await t.test(piece,t=>{
    const f=enrolledFixture(t);
    const transfer=runFixture('transfer',{root:f.root,workflow:f.workflow,nextSession:f.nextSession});
    assert.equal(transfer.rc,0);
    const state=f.readState(), k=state.execution.project_knowledge;
    const authority=JSON.parse(fs.readFileSync(path.join(f.root,k.recovery_authority.ref),'utf8'));
    const transferRecord=JSON.parse(fs.readFileSync(path.join(f.root,k.owner_transfers[0].ref),'utf8'));
    const retirement=JSON.parse(fs.readFileSync(path.join(f.root,transferRecord.declaration.ref),'utf8'));
    const refs={
      authority:k.recovery_authority.ref,
      'trust-choice':authority.trust_choice.ref,
      retirement:transferRecord.declaration.ref,
      transfer:k.owner_transfers[0].ref,
      'state snapshot':'.agents/orchestration/runtime/'+f.workflow+'-evidence/core-owner-state-'+retirement.state_sha256+'.bin'
    };
    const guard=createCoreTaskGuard();
    guard.bind(f.workflow,f.next);
    const event={toolName:'bash',input:{command:'true'}};
    assert.equal(guard.guardWrite(event,f.next),undefined);
    fs.unlinkSync(path.join(f.root,refs[piece]));
    const verdict=guard.guardWrite(event,f.next);
    assert.equal(verdict?.block,true,`${piece}: ${JSON.stringify(verdict)}`);
  });
});

test('terminal release audit is repeated after history evidence changes', t=>{
  const f=fixture(t);
  gitIgnoreRuntime(f);
  const historyPath=path.join(f.root,f.state.history[0].ordinary_decision.ref);
  const expected=fs.readFileSync(historyPath);
  const audit=()=>assert.deepEqual(fs.readFileSync(historyPath),expected);
  const guard=createCoreTaskGuard(()=>assert.fail('must not claim'),undefined,undefined,audit);
  guard.bind(f.workflow,f.ctx);
  f.state.current_state='CANCELLED'; f.state.status='cancelled';
  delete f.state.execution.project_knowledge.outstanding_boundary;
  f.put(f.stateRef,f.state);
  fs.unlinkSync(path.join(f.root,f.bindingRef));
  const ordinary={...f.event,input:{agent:'implementer',task:'ordinary'}};
  assert.equal(guard.before(ordinary,f.ctx),undefined);
  fs.writeFileSync(historyPath,'{}');
  assert.equal(guard.before(ordinary,f.ctx)?.block,true);
});

test('shared_checkout: changed state and binding authority are rechecked rather than cached', t => {
  const f = enrolledFixture(t);
  const runner = claimRunnerFor(f);
  const guard = createCoreTaskGuard(runner);
  guard.bind(f.workflow, f.original);
  const transfer = runFixture('transfer', {root:f.root, workflow:f.workflow, nextSession:f.nextSession});
  assert.equal(transfer.rc, 0);
  guard.bind(f.workflow, f.next);
  const pointer = f.readState().execution.project_knowledge.outstanding_boundary;

  assert.equal(guard.guardWrite({toolName:'bash', input:{command:'true'}}, f.next), undefined);
  assert.equal(guard.guardWrite({toolName:'bash', input:{command:'true'}}, f.next), undefined);

  const event = markedEvent(f, pointer, 'byte-call');
  assert.equal(guard.guardWrite(event, f.next), undefined);
  const changed = f.readState();
  changed.metadata = {...changed.metadata, byte_change: 'between phases'};
  f.writeState(changed);
  const recheck = countSpawns(() => ({verdict: guard.before(event, f.next, {commit:false})}));
  assert.equal(recheck.verdict, undefined);

  const bindingPath = path.join(f.root, '.agents/orchestration/runtime/' + f.workflow + '-evidence/core-session-binding.json');
  const binding = fs.readFileSync(bindingPath);
  const broken = JSON.parse(binding.toString('utf8'));
  broken.session_sha256 = 'f'.repeat(64);
  fs.writeFileSync(bindingPath, canonical(broken));
  const failedEvent = markedEvent(f, pointer, 'failed-call');
  const firstTry = countSpawns(() => ({verdict: guard.guardWrite(failedEvent, f.next)}));
  assert.equal(firstTry.verdict?.block, true);
  assert.match(firstTry.verdict.reason, /foreign or retired owner|binding|lineage/i);
  const secondTry = countSpawns(() => ({verdict: guard.before(failedEvent, f.next, {commit:false})}));
  assert.equal(secondTry.verdict?.block, true);
  assert.match(secondTry.verdict.reason, /foreign or retired owner|binding|lineage/i);
  assert.equal(runner.count(), 0);
  fs.writeFileSync(bindingPath, binding);
});

test('VP-012 enrolled workflow without a retained binding is refused', t => {
  const f = enrolledFixture(t);
  const armed = runFixture('arm', {root:f.root, workflow:f.workflow, nativeOwner:'current', ownerEpoch:0});
  const runner = claimRunnerFor(f);
  const guard = createCoreTaskGuard(runner);
  guard.bind(f.workflow, f.original);
  const before = fs.readFileSync(f.statePath);
  fs.rmSync(path.join(f.root, '.agents/orchestration/runtime/' + f.workflow + '-evidence/core-session-binding.json'));
  fs.rmSync(path.join(f.root, '.agents/orchestration/runtime/.knowledge-core-session-binding.json'), {force:true});
  assert.equal(guard.guardWrite({toolName:'bash', input:{command:'true'}}, f.original)?.reason,
    'Knowledge core candidate: original durable binding required');
  assert.equal(guard.before(markedEvent(f, armed.pointer, 'no-binding-call'), f.original)?.reason,
    'Knowledge core candidate: original durable binding required');
  const third = path.join(f.root, 'third.jsonl');
  fs.writeFileSync(third, '{}\n');
  assert.throws(() => createCoreTaskGuard(() => assert.fail('must not claim')).bind(f.workflow, f.ctx(third)),
    /original durable binding required for enrolled workflow/);
  assert.deepEqual(fs.readFileSync(f.statePath), before);
  assert.equal(runner.count(), 0);
});

test('VP-013 owner state change during admission is refused', t => {
  const f = enrolledFixture(t);
  const armed = runFixture('arm', {root:f.root, workflow:f.workflow, nativeOwner:'current', ownerEpoch:0});
  const runner = claimRunnerFor(f);
  const guard = createCoreTaskGuard(runner);
  guard.bind(f.workflow, f.original);
  const originalSpawn = cp.spawnSync;
  const originalRead = fs.readFileSync;
  let afterPython = false;
  let flipped = false;
  cp.spawnSync = (command, ...rest) => {
    if (command === 'python' || command === 'python3') afterPython = true;
    return originalSpawn(command, ...rest);
  };
  syncBuiltinESMExports();
  fs.readFileSync = (file, ...args) => {
    const buffer = originalRead(file, ...args);
    if (afterPython && !flipped && path.resolve(String(file)) === path.resolve(f.statePath)) {
      flipped = true;
      const changed = JSON.parse(buffer.toString('utf8'));
      changed.metadata = {...changed.metadata, changed: 'during admission'};
      return Buffer.from(JSON.stringify(changed));
    }
    return buffer;
  };
  let verdict;
  try {
    verdict = guard.before(markedEvent(f, armed.pointer, 'changed-call'), f.original);
  } finally {
    fs.readFileSync = originalRead;
    cp.spawnSync = originalSpawn;
    syncBuiltinESMExports();
  }
  assert.equal(verdict?.block, true);
  assert.equal(verdict.reason, 'Knowledge core candidate: owner state changed during admission');
  assert.equal(runner.count(), 0);
});

test('VP-014 armed boundary with a foreign native owner is refused', t => {
  const f = enrolledFixture(t);
  const armed = runFixture('arm', {root:f.root, workflow:f.workflow, nativeOwner:f.nextOwner, ownerEpoch:0});
  const runner = claimRunnerFor(f);
  const guard = createCoreTaskGuard(runner);
  guard.bind(f.workflow, f.original);
  const verdict = guard.before(markedEvent(f, armed.pointer, 'armed-call'), f.original);
  assert.equal(verdict?.block, true);
  assert.equal(verdict.reason, 'Knowledge core candidate: armed boundary differs from current authorized owner');
  assert.equal(runner.count(), 0);
});

test('VP-015 owner epoch mismatch has one exact message and a matching control is admitted', t => {
  const f = enrolledFixture(t);
  const runner = claimRunnerFor(f);
  const guard = createCoreTaskGuard(runner);
  guard.bind(f.workflow, f.original);
  const transfer = runFixture('transfer', {root:f.root, workflow:f.workflow, nextSession:f.nextSession});
  assert.equal(transfer.rc, 0);
  guard.bind(f.workflow, f.next);
  let state = f.readState();
  const pointer = state.execution.project_knowledge.outstanding_boundary;
  const value = JSON.parse(fs.readFileSync(path.join(f.root, pointer.ref), 'utf8'));
  const mismatched = f.write(pointer.ref, {...value, owner_epoch: 0});
  state.execution.project_knowledge.outstanding_boundary = mismatched;
  f.writeState(state);
  const refusal = guard.before(markedEvent(f, mismatched, 'mismatch-call'), f.next);
  assert.equal(refusal?.block, true);
  assert.equal(refusal.reason, 'Knowledge core candidate: current outstanding boundary differs from dispatch');
  assert.equal(runner.count(), 0);
  const matching = f.write(pointer.ref, {...value, owner_epoch: 1});
  state = f.readState();
  state.execution.project_knowledge.outstanding_boundary = matching;
  f.writeState(state);
  assert.equal(guard.before(markedEvent(f, matching, 'control-call'), f.next), undefined);
  assert.equal(runner.count(), 1);
});

// ---------------------------------------------------------------------------------------------
// Genuine S native publication (VP-001, VP-003). The Python driver bootstraps a real isolated S delivery
// (fixture-local writer switch only), pins this machine's main session path digest before arming, and captures
// armed, unclaimed boundaries. Everything below runs through the committed guard callbacks and the real
// activation-publish CLI; the Harness enrollment and claim-writing substitutes are never used.
// ---------------------------------------------------------------------------------------------
const SCRIPTS = path.join(REPO_ROOT, '.agents/scripts');
const PY = process.env.PYTHON || 'python';
const DRIVER = path.join(REPO_ROOT, '.agents/tests/test_knowledge_candidate_integration.py');
const digestOf = file => hash(Buffer.from(fs.realpathSync.native(file)));
const sBuilds = new Map();
after(() => { for (const build of sBuilds.values()) fs.rmSync(build.base, {recursive: true, force: true}); });

// kind: 'pre' (tester correction), 'IMPLEMENTATION' (mutation correction), 'CODE_REVIEW' (review correction).
// Lifecycle builds run serially, one per requested kind.
function sBuild(kind) {
  if (!sBuilds.has(kind)) {
    const base = fs.mkdtempSync(path.join(os.tmpdir(), 's-native-'));
    sBuilds.set(kind, {base});
    const out = execFileSync(PY, [DRIVER, 's-native-build', base, kind],
      {cwd: path.dirname(DRIVER), encoding: 'utf8', maxBuffer: 1 << 29, timeout: 1200000});
    Object.assign(sBuilds.get(kind), JSON.parse(out.trim().split('\n').at(-1)));
  }
  return sBuilds.get(kind);
}

// Child CLIs cannot see a Python patch of the release switch; this temporary sitecustomize (outside the
// repository) flips the same constant in every interpreter the guard spawns, and is undone afterwards.
function sWriterShim(t) {
  const shim = fs.mkdtempSync(path.join(os.tmpdir(), 's-writer-'));
  fs.writeFileSync(path.join(shim, 'sitecustomize.py'), 'import sys\nsys.path.insert(0, ' + JSON.stringify(SCRIPTS) +
    ')\nimport workflow_definition\nworkflow_definition.S_PROFILE_WRITER_ENABLED = True\n');
  const previous = process.env.PYTHONPATH;
  process.env.PYTHONPATH = shim + (previous ? path.delimiter + previous : '');
  t.after(() => {
    if (previous === undefined) delete process.env.PYTHONPATH; else process.env.PYTHONPATH = previous;
    fs.rmSync(shim, {recursive: true, force: true});
  });
}

// The fixture workspace carries no scripts: an injected runner invokes the real CLI against it. It never writes state.
function sRunner(root, workflow, expected, request, operation = 'claim') {
  const result = cp.spawnSync(PY, [path.join(SCRIPTS, 'knowledge_runtime.py'), '--root', '.', '--state',
    '.agents/orchestration/runtime/' + workflow + '.json', '--phase', 'activation-publish', '--publish-operation', operation,
    '--expected-state-sha256', expected, '--core-request', request.ref], {cwd: root, encoding: 'utf8', timeout: 120000});
  if (result.error || result.status !== 0) throw new Error('claim refused: ' + result.stdout + result.stderr);
}

function sFixture(t, kind, name, runner = sRunner) {
  sWriterShim(t);
  const build = sBuild(kind), cap = build.captures[name];
  // A recovery-authorized capture pins its original binding bytes, including the workspace path, so it is restored there.
  const recovered = kind.endsWith(':recovery');
  const pinned = recovered ? JSON.parse(fs.readFileSync(path.join(cap.root, LEGACY_BINDING), 'utf8')).workspace : null;
  if (recovered) {
    // Only a direct, absent <tmpdir>/tmp*/ws child is ever created, and only that exclusively owned parent is removed.
    const parent = path.dirname(pinned);
    assert.equal(path.dirname(parent), fs.realpathSync.native(os.tmpdir()), 'pinned workspace must sit under the temp directory');
    assert.ok(path.basename(pinned) === 'ws' && path.basename(parent).startsWith('tmp'), 'unexpected pinned workspace shape');
    fs.mkdirSync(parent);
    fs.mkdirSync(pinned);
  }
  const root = recovered ? pinned : fs.realpathSync.native(fs.mkdtempSync(path.join(os.tmpdir(), 's-guard-')));
  const sessions = fs.mkdtempSync(path.join(os.tmpdir(), 's-sessions-'));
  fs.cpSync(cap.root, root, {recursive: true});
  t.after(() => {
    fs.rmSync(recovered ? path.dirname(root) : root, {recursive: true, force: true});
    fs.rmSync(sessions, {recursive: true, force: true});
  });
  if (!recovered) {
    const bindingFile = path.join(root, LEGACY_BINDING);
    fs.writeFileSync(bindingFile, JSON.stringify({...JSON.parse(fs.readFileSync(bindingFile, 'utf8')), workspace: root}));
  }
  const workflow = build.workflow, dir = '.agents/orchestration/runtime/';
  const f = {root, workflow, cap, build, sessions, stateRef: dir + workflow + '.json', evidenceRef: dir + workflow + '-evidence/',
    owner: digestOf(build.main), ctx: {cwd: root, agent: {kind: 'main'}, sessionManager: {getSessionFile: () => build.main}}};
  Object.assign(f, {
    abs: ref => path.join(root, ref),
    bytes: ref => fs.readFileSync(path.join(root, ref)),
    exists: ref => fs.existsSync(path.join(root, ref)),
    json: ref => JSON.parse(fs.readFileSync(path.join(root, ref), 'utf8')),
    state: () => JSON.parse(fs.readFileSync(path.join(root, f.stateRef), 'utf8')),
    stateBytes: () => fs.readFileSync(path.join(root, f.stateRef)),
    listing: () => fs.readdirSync(path.join(root, f.evidenceRef)).sort(),
    lifecycle: (boundary, phase) => f.evidenceRef + 'core-lifecycle-' + boundary.sha256 + '-' + phase + '.json',
    pointer: ref => ({ref, sha256: hash(fs.readFileSync(path.join(root, ref)))}),
    session: (id, transcript) => {
      const file = path.join(sessions, id + '.jsonl');
      fs.writeFileSync(file, transcript ? Buffer.from(transcript, 'base64') : '{}\n');
      return file;
    },
    guard: () => createCoreTaskGuard(runner),
    knowledge: () => f.state().execution.project_knowledge,
    markerRef: f.evidenceRef + 'core-parent-live.json',
    // Every immutable lifecycle/writer record by name, with its exact bytes.
    retained: () => Object.fromEntries(f.listing().filter(n => /^core-(lifecycle|writer)/.test(n) && !n.includes('rejected'))
      .map(n => [n, f.bytes(f.evidenceRef + n).toString('hex')])),
    rejections: () => f.listing().filter(n => n.endsWith('-lifecycle-rejected.json')),
  });
  return f;
}

// console.warn carries the guard's non-throwing lifecycle diagnostics.
function quiet(run) {
  const warnings = [], original = console.warn;
  console.warn = (...args) => warnings.push(args.join(' '));
  try { run(); } finally { console.warn = original; }
  return warnings;
}

const entryOf = state => hash(Buffer.from(JSON.stringify(state.history?.at(-1) ?? null)));
const HOLDER = 'import sys\nfrom pathlib import Path\nsys.path.insert(0, sys.argv[1])\n' +
  'from runtime_state_publication import publication_guard\nwith publication_guard(Path(sys.argv[2])):\n' +
  '    print("held", flush=True)\n    sys.stdin.readline()\n';

// A real second process holds the cooperating publication guard until released over a pipe (no sleeps).
function holdPublication(statePath) {
  const holder = cp.spawn(PY, ['-c', HOLDER, SCRIPTS, statePath], {stdio: ['pipe', 'pipe', 'pipe']});
  let out = '', err = '';
  holder.stderr.setEncoding('utf8');
  holder.stderr.on('data', chunk => { err += chunk; });
  holder.stdout.setEncoding('utf8');
  const ready = new Promise((resolve, reject) => {
    holder.stdout.on('data', chunk => { out += chunk; if (out.includes('held')) resolve(); });
    holder.on('error', reject);
    holder.on('exit', code => reject(new Error('holder exited early ' + code + ' ' + err)));
  });
  const release = async () => {
    const exited = new Promise(resolve => holder.on('exit', resolve));
    holder.stdin.write('release\n');
    holder.stdin.end();
    assert.equal(await exited, 0, err);
  };
  return {ready, release, kill: () => holder.kill()};
}

// The serialized bridge request exactly as the guard builds it. Used only to vary one targeted identity
// beyond what the guard itself can reach; every row below is also checked for state and evidence invariance.
function bridge(f, request) {
  const code = 'import sys,json; from pathlib import Path; sys.path.insert(0,sys.argv[1]); from knowledge_worktree import ' +
    'publish_flex_native; print(json.dumps(publish_flex_native(Path(sys.argv[2]),json.load(sys.stdin))))';
  const body = {workflow_id: f.workflow, state_sha256: hash(f.stateBytes()), owner: f.owner, phase: null, ...request,
    raw: JSON.stringify(request.value) + '\n'};
  return cp.spawnSync(PY, ['-c', code, SCRIPTS, f.root], {input: JSON.stringify(body), encoding: 'utf8', cwd: f.root, timeout: 60000});
}

const taskEvent = (agent, text, id) => ({toolName: 'task', toolCallId: id,
  input: {tasks: [{agent, task: 'Assignment\n' + text}]}});

test('s_native_publication: held guard refuses native start without fallback; released start, writer receipt and terminal link exactly', async t => {
  const f = sFixture(t, 'pre', 's_armed_implementation');
  const {boundary, dispatch, role, scope} = f.cap;
  assert.equal(role, 'implementer');
  const guard = f.guard();
  assert.equal(guard.before(taskEvent(role, 'KNOWLEDGE_CORE_BOUNDARY ' + dispatch + ' ' + boundary.sha256, 'impl-call'), f.ctx), undefined);
  // Genuine claim published by the real CLI, then durable native admission published by the serialized bridge.
  const claim = f.knowledge().dispatch_claim, boundaryValue = f.json(boundary.ref);
  assert.deepEqual(f.json(claim.ref), {contract: 'knowledge-core-dispatch-claim/v1', workflow_id: f.workflow, boundary,
    dispatch_id: dispatch, intent_digest: boundaryValue.intent_digest});
  const admission = f.pointer(f.lifecycle(boundary, 'admitted'));
  assert.deepEqual(f.json(admission.ref), {contract: 'knowledge-core-native-admission/v1', workflow_id: f.workflow,
    boundary, claim, dispatch_id: dispatch, role, state: 'IMPLEMENTATION', owner: f.owner, tool_call_id: 'impl-call', index: 0});
  const childFile = f.session('impl-child', f.cap.transcript);
  const started = {parentToolCallId: 'impl-call', index: 0, agent: role, id: 'impl-child', sessionFile: childFile, status: 'started'};
  const stateAfterClaim = f.stateBytes();

  // Contention inside the serialized native publication, after durable admission and before the start callback.
  const holder = holdPublication(f.abs(f.stateRef));
  let released = false;
  t.after(() => { if (!released) holder.kill(); });
  await holder.ready;
  const listing = f.listing(), retained = f.retained();
  const warnings = quiet(() => guard.lifecycle(started));
  assert.match(warnings.join('\n'), /serialized native publication refused[\s\S]*Cooperating publication guard is held/);
  assert.deepEqual(f.stateBytes(), stateAfterClaim);
  assert.deepEqual(f.retained(), retained);
  assert.equal(f.exists(f.lifecycle(boundary, 'started')), false);
  assert.equal(f.exists(f.markerRef), false);
  const added = f.listing().filter(name => !listing.includes(name));
  assert.equal(added.length, 1);
  assert.match(added[0], /-lifecycle-rejected\.json$/);
  const rejected = f.json(f.evidenceRef + added[0]);
  assert.equal(rejected.status, 'started');
  assert.deepEqual(rejected.claim, claim);
  assert.match(rejected.reason, /^serialized native publication refused/);
  assert.match(rejected.reason, /Cooperating publication guard is held/);
  released = true;
  await holder.release();

  // Same callback after release (the claimed boundary is never redispatched).
  assert.deepEqual(quiet(() => guard.lifecycle(started)), []);
  const session = digestOf(childFile);
  assert.deepEqual(f.json(f.lifecycle(boundary, 'started')), {contract: 'knowledge-core-native-start/v1', admission,
    child_id: 'impl-child', session_sha256: session});
  const marker = {contract: 'knowledge-core-parent/v1', workflow_id: f.workflow, owner: f.owner, state: 'IMPLEMENTATION', role,
    entry: entryOf(f.state()), claim, boundary, id: 'impl-child', session_sha256: session, call_id: 'impl-call'};
  assert.deepEqual(f.json(f.markerRef), marker);

  // Delegated writer while the parent is live: marker binds claim, parent, nested child and the allowed scope.
  const parent = {kind: 'sub', depth: 1, name: role, id: 'impl-child'};
  const envelope = {delegation_id: 'worker1', parent: {id: 'impl-child', role}, child: {role: 'worker'},
    runtime_state_ref: f.stateRef, mutation_boundary: {write_intent: 'production', ownership: 'approved_production',
      baseline_required: true, workspace_baseline_ref: boundaryValue.baseline.ref, allowed_paths: [scope[0]]}};
  assert.equal(coreNestedReason(f.root, parent, childFile, envelope), undefined);
  assert.match(coreNestedReason(f.root, parent, childFile, {...envelope,
    mutation_boundary: {...envelope.mutation_boundary, allowed_paths: ['src/other.py']}}), /not inside/);
  const writerChild = 'impl-child.worker1';
  assert.equal(reserveCoreWriter(f.root, parent, childFile, envelope, writerChild, 'nested-call'), true);
  const writerRef = f.evidenceRef + 'core-writer-' + hash(Buffer.from(writerChild)) + '.json';
  const reservation = {contract: 'knowledge-core-delegated-writer/v1', workflow_id: f.workflow, parent_id: 'impl-child',
    child_id: writerChild, parent_tool_call_id: 'nested-call', claim, allowed_paths: [scope[0]]};
  assert.deepEqual(f.json(writerRef), reservation);
  // Foreign claim, out-of-scope path and foreign terminal identities cannot delegate or settle a writer.
  assert.notEqual(bridge(f, {operation: 'writer', value: {...reservation, child_id: 'impl-child.other',
    claim: f.pointer(f.lifecycle(boundary, 'admitted'))}}).status, 0);
  assert.notEqual(bridge(f, {operation: 'writer', value: {...reservation, child_id: 'impl-child.other',
    allowed_paths: ['src/other.py']}}).status, 0);
  assert.equal(releaseCoreWriter(f.root, {agent: 'worker', id: writerChild, parentToolCallId: 'foreign', status: 'completed'}), false);
  const writerMarker = f.pointer(writerRef);
  // The writer is released while the parent marker is still live (first writer-terminal publication needs it).
  assert.equal(releaseCoreWriter(f.root, {agent: 'worker', id: writerChild, parentToolCallId: 'nested-call', status: 'completed'}), true);
  assert.deepEqual(f.json(f.evidenceRef + 'core-writer-terminal-' + writerMarker.sha256 + '.json'),
    {contract: 'knowledge-core-writer-terminal/v1', workflow_id: f.workflow, marker: writerMarker, reservation, status: 'completed'});
  assert.equal(f.exists(f.markerRef), true);

  // Terminal pins the exact admission and start; the marker disappears only now.
  const done = {...started, status: 'completed'};
  assert.deepEqual(quiet(() => guard.lifecycle(done)), []);
  assert.deepEqual(f.json(f.lifecycle(boundary, 'terminal')), {contract: 'knowledge-core-native-terminal/v1', admission,
    started: f.pointer(f.lifecycle(boundary, 'started')), child_id: 'impl-child', session_sha256: session, status: 'completed'});
  assert.equal(f.exists(f.markerRef), false);
  assert.deepEqual(f.stateBytes(), stateAfterClaim);

  // Exact replay is byte-stable; a foreign or conflicting child never changes retained authority.
  const frozen = f.retained(), frozenListing = f.listing();
  assert.deepEqual(quiet(() => { guard.lifecycle(started); guard.lifecycle(done); }), []);
  assert.deepEqual(f.retained(), frozen);
  assert.deepEqual(f.listing(), frozenListing);
  assert.match(quiet(() => guard.lifecycle({...done, id: 'foreign-child'})).join('\n'), /conflicting native lifecycle replay|differs/);
  assert.deepEqual(f.retained(), frozen);
  assert.equal(f.exists(f.markerRef), false);
});

test('s_native_publication: idle planner keeps unclaimed marker creation and cleanup', t => {
  const f = sFixture(t, 'pre', 's_idle_planning');
  const guard = f.guard(), before = f.stateBytes();
  assert.equal(guard.before(taskEvent('planner', 'Draft the plan', 'plan-call'), f.ctx), undefined);
  const childFile = f.session('plan-child');
  const started = {parentToolCallId: 'plan-call', index: 0, agent: 'planner', id: 'plan-child', sessionFile: childFile, status: 'started'};
  assert.deepEqual(quiet(() => guard.lifecycle(started)), []);
  const state = f.state();
  assert.deepEqual(f.json(f.markerRef), {contract: 'knowledge-core-parent/v1', workflow_id: f.workflow, owner: f.owner,
    state: state.current_state, role: 'planner', entry: entryOf(state), claim: null, boundary: null, id: 'plan-child',
    session_sha256: digestOf(childFile), call_id: 'plan-call'});
  assert.deepEqual(quiet(() => guard.lifecycle({...started, status: 'completed'})), []);
  assert.equal(f.exists(f.markerRef), false);
  assert.deepEqual(f.stateBytes(), before);
  assert.deepEqual(f.retained(), {});
});

const correctionEvent = c => taskEvent(c.role, 'KNOWLEDGE_CORE_CORRECTION ' + c.parentDispatch + ' ' + c.index + ' ' + c.boundary.sha256, c.child);
const originalOf = k => k.outstanding_boundary ?? k.expected_review;

// One genuine S correction through the committed guard: real claim and admission, native start (parent marker
// for implementer and reviewer only), refused delegation, terminal, replay, then the real resolve and commit.
async function correctionThroughGuard(t, kind, name, {marker}) {
  const f = sFixture(t, kind, name), c = f.cap, guard = f.guard();
  const k0 = f.knowledge(), parentBoundary = originalOf(k0), parentClaim = k0.dispatch_claim;
  assert.ok(parentClaim && parentBoundary && c.boundary.sha256 === k0.correction_boundary.sha256);
  assert.equal('correction_claim' in k0, false);
  const parentRetained = f.retained();
  assert.ok(Object.keys(parentRetained).some(n => n.includes(parentBoundary.sha256 + '-terminal')), 'parent completed through the guard');
  const childBoundary = f.json(c.boundary.ref);
  // Child constructors omit the original entry and epoch; the original parent frontier carries them.
  assert.equal('entry_sequence' in childBoundary || 'owner_epoch' in childBoundary, false);
  assert.deepEqual([childBoundary.parent_boundary, childBoundary.parent_claim], [parentBoundary, parentClaim]);

  assert.equal(guard.before(correctionEvent(c), f.ctx), undefined);
  const k1 = f.knowledge(), claim = k1.correction_claim;
  assert.deepEqual(f.json(claim.ref), {contract: 'knowledge-core-dispatch-claim/v1', workflow_id: f.workflow,
    boundary: c.boundary, dispatch_id: childBoundary.dispatch_id, intent_digest: childBoundary.intent_digest});
  // The original parent claim and its completed evidence are untouched; only the child SHA names new lifecycle records.
  assert.deepEqual([originalOf(k1), k1.dispatch_claim], [parentBoundary, parentClaim]);
  const admission = f.pointer(f.lifecycle(c.boundary, 'admitted'));
  assert.deepEqual(f.json(admission.ref), {contract: 'knowledge-core-native-admission/v1', workflow_id: f.workflow,
    boundary: c.boundary, claim, dispatch_id: childBoundary.dispatch_id, role: c.role, state: childBoundary.state,
    owner: f.owner, tool_call_id: c.child, index: 0});
  const stateAfterClaim = f.stateBytes();
  const added = Object.keys(f.retained()).filter(n => !(n in parentRetained));
  assert.deepEqual(added, ['core-lifecycle-' + c.boundary.sha256 + '-admitted.json']);

  const childFile = f.session(c.child, c.transcript);
  const started = {parentToolCallId: c.child, index: 0, agent: c.role, id: c.child, sessionFile: childFile, status: 'started'};
  assert.deepEqual(quiet(() => guard.lifecycle(started)), []);
  const session = digestOf(childFile);
  assert.deepEqual(f.json(f.lifecycle(c.boundary, 'started')),
    {contract: 'knowledge-core-native-start/v1', admission, child_id: c.child, session_sha256: session});
  if (marker) {
    assert.deepEqual(f.json(f.markerRef), {contract: 'knowledge-core-parent/v1', workflow_id: f.workflow, owner: f.owner,
      state: childBoundary.state, role: c.role, entry: entryOf(f.state()), claim, boundary: c.boundary, id: c.child,
      session_sha256: session, call_id: c.child});
  } else {
    assert.equal(f.exists(f.markerRef), false, 'a tester correction never creates a parent marker');
  }

  // No correction delegates: the nested spawn and any nested task are refused and write nothing.
  const child = {kind: 'sub', depth: 1, name: c.role, id: c.child};
  const childCtx = {cwd: f.root, agent: child, sessionManager: {getSessionFile: () => childFile}};
  const envelope = {delegation_id: 'worker1', parent: {id: c.child, role: c.role}, child: {role: 'worker'},
    runtime_state_ref: f.stateRef, mutation_boundary: {write_intent: 'production', ownership: 'approved_production',
      baseline_required: true, workspace_baseline_ref: childBoundary.baseline?.ref ?? 'x', allowed_paths: [c.artifact]}};
  if (marker) assert.throws(() => reserveCoreWriter(f.root, child, childFile, envelope, c.child + '.worker1', 'nested-call'), /Knowledge core delegation/);
  else assert.equal(reserveCoreWriter(f.root, child, childFile, envelope, c.child + '.worker1', 'nested-call'), false);
  assert.equal(f.listing().some(n => n.startsWith('core-writer-')), false);
  assert.match(guard.before({toolName: 'task', toolCallId: 'nested-task', input: {agent: 'thinker', task: 'nested'}}, childCtx)?.reason ?? '',
    /correction_execution_forbidden/);
  assert.equal(guard.guardWrite({toolName: 'bash', input: {command: 'echo hi'}}, childCtx)?.block, true);
  // An implementer or tester correction rewrites its one canonical artifact; a reviewer correction is return-only.
  if (c.successor) assert.equal(guard.guardWrite({toolName: 'write', input: {path: f.abs(c.artifact)}}, childCtx)?.block, true);
  else assert.equal(guard.guardWrite({toolName: 'write', input: {path: f.abs(c.artifact)}}, childCtx), undefined);

  // The child leaves the corrected canonical artifact; terminal pins admission and start exactly.
  const successorFile = path.join(f.sessions, 'corrected-return.json');
  fs.writeFileSync(c.successor ? successorFile : f.abs(c.artifact), Buffer.from(c.corrected, 'base64'));
  const done = {...started, status: 'completed'};
  // The genuine terminal callback publishes the immutable terminal record and itself removes the exact marker.
  assert.deepEqual(quiet(() => guard.lifecycle(done)), []);
  assert.deepEqual(f.json(f.lifecycle(c.boundary, 'terminal')), {contract: 'knowledge-core-native-terminal/v1', admission,
    started: f.pointer(f.lifecycle(c.boundary, 'started')), child_id: c.child, session_sha256: session, status: 'completed'});
  assert.equal(f.exists(f.markerRef), false);
  assert.deepEqual(f.stateBytes(), stateAfterClaim);
  for (const ptr of [claim, c.boundary, admission, f.json(f.lifecycle(c.boundary, 'started')).admission,
      f.json(f.lifecycle(c.boundary, 'terminal')).started, parentBoundary, parentClaim])
    assert.equal(hash(f.bytes(ptr.ref)), ptr.sha256, ptr.ref);

  // Exact replay is byte-stable; a foreign or conflicting child changes no retained authority.
  const frozen = f.retained(), frozenListing = f.listing();
  assert.deepEqual(quiet(() => { guard.lifecycle(started); guard.lifecycle(done); }), []);
  assert.deepEqual([f.retained(), f.listing()], [frozen, frozenListing]);
  assert.notDeepEqual(quiet(() => guard.lifecycle({...done, id: 'foreign-child'})), []);
  assert.deepEqual(f.retained(), frozen);

  // Real resolve and commit: settlement charges once, the original parent claim and evidence stay intact.
  const settled = JSON.parse(execFileSync(PY, [DRIVER, 's-native-settle', f.root, childFile, ...(c.successor ? [successorFile] : [])],
    {cwd: path.dirname(DRIVER), encoding: 'utf8', maxBuffer: 1 << 28}).trim().split('\n').at(-1));
  assert.deepEqual([settled.outcome, settled.committed, settled.replay, settled.replay_stable, settled.slot_corrections],
    ['corrected', 'correction_committed', 'correction_already_committed', true, 1]);
  const k2 = f.knowledge();
  assert.deepEqual([originalOf(k2), k2.dispatch_claim], [parentBoundary, parentClaim]);
  assert.equal('correction_boundary' in k2 || 'correction_claim' in k2, false);
  const [lineageDispatch, rows] = Object.entries(k2.correction_lineage)[0];
  assert.equal(lineageDispatch, c.parentDispatch);
  assert.deepEqual(rows.map(row => [row.index, row.boundary, row.resolution !== null]), [[1, c.boundary, true]]);
  for (const [name, hex] of Object.entries(parentRetained)) assert.equal(f.bytes(f.evidenceRef + name).toString('hex'), hex, name);
  // A restarted guard replays the settled callbacks from retained admission without new authority.
  const restarted = f.guard(), settledBytes = f.stateBytes(), settledRetained = f.retained(), settledListing = f.listing();
  restarted.attach(f.ctx);
  assert.deepEqual(quiet(() => { restarted.lifecycle(started); restarted.lifecycle(done); }), []);
  assert.deepEqual([f.stateBytes(), f.retained(), f.listing()], [settledBytes, settledRetained, settledListing]);
  return {f, c};
}

test('s_native_correction: mutation correction publishes under its own identity through the guard', async t => {
  await correctionThroughGuard(t, 'IMPLEMENTATION', 's_correction_armed_implementation', {marker: true});
});

test('s_native_correction: review correction publishes under its own identity through the guard', async t => {
  await correctionThroughGuard(t, 'CODE_REVIEW', 's_correction_armed_code_review', {marker: true});
});

test('s_native_correction: tester correction publishes without a parent marker', async t => {
  await correctionThroughGuard(t, 'pre', 's_correction_armed_pre_implement_testing', {marker: false});
});

test('s_native_correction: exclusive veto before start names its exact claim and owner and permits no start', t => {
  // The guard publishes the owner's pre-start veto for an ordinary claim whose admission failed after the durable claim.
  const ordinary = sFixture(t, 'pre', 's_armed_implementation', (...args) => {
    sRunner(...args);
    throw new Error('simulated publication reply failure');
  });
  const o = ordinary.cap, boundaryValue = ordinary.json(o.boundary.ref);
  assert.equal(ordinary.guard().before(taskEvent(o.role, 'KNOWLEDGE_CORE_BOUNDARY ' + o.dispatch + ' ' + o.boundary.sha256, 'impl-call'),
    ordinary.ctx).block, true);
  const ordinaryClaim = ordinary.knowledge().dispatch_claim;
  assert.deepEqual(ordinary.json(ordinary.lifecycle(o.boundary, 'vetoed')), {contract: 'knowledge-core-native-veto/v1',
    workflow_id: ordinary.workflow, boundary: o.boundary, claim: ordinaryClaim, dispatch_id: o.dispatch, role: o.role,
    state: boundaryValue.state, owner: ordinary.owner, tool_call_id: 'impl-call', index: 0,
    reason: 'simulated publication reply failure'});
  assert.equal(ordinary.exists(ordinary.lifecycle(o.boundary, 'admitted')) || ordinary.exists(ordinary.lifecycle(o.boundary, 'started')), false);

  // A charged correction claim is vetoed through the same serialized bridge: exact claim and owner, no admission or start.
  const f = sFixture(t, 'pre', 's_correction_armed_pre_implement_testing', (...args) => {
    sRunner(...args);
    throw new Error('simulated publication reply failure');
  });
  const c = f.cap, childBoundary = f.json(c.boundary.ref), guard = f.guard();
  const parentClaim = f.knowledge().dispatch_claim;
  assert.equal(guard.before(correctionEvent(c), f.ctx).block, true);
  const claim = f.knowledge().correction_claim;
  assert.ok(claim);
  assert.equal(f.exists(f.lifecycle(c.boundary, 'admitted')), false);
  const veto = {contract: 'knowledge-core-native-veto/v1', workflow_id: f.workflow, boundary: c.boundary, claim,
    dispatch_id: childBoundary.dispatch_id, role: c.role, state: childBoundary.state, owner: f.owner, tool_call_id: c.child,
    index: 0, reason: 'owner refused before native start'};
  const published = bridge(f, {operation: 'lifecycle', phase: 'vetoed', value: veto});
  assert.equal(published.status, 0, published.stderr);
  assert.deepEqual(f.json(f.lifecycle(c.boundary, 'vetoed')), veto);
  assert.deepEqual(f.knowledge().dispatch_claim, parentClaim);
  const state = f.stateBytes(), retained = f.retained(), listing = f.listing();
  const childFile = f.session(c.child, c.transcript);
  const admitted = bridge(f, {operation: 'lifecycle', phase: 'admitted', value: {...veto, contract: 'knowledge-core-native-admission/v1',
    reason: undefined}});
  assert.notEqual(admitted.status, 0);
  assert.match(admitted.stderr, /contradicts retained veto|identity differs/);
  const started = bridge(f, {operation: 'lifecycle', phase: 'started', value: {contract: 'knowledge-core-native-start/v1',
    admission: f.pointer(f.lifecycle(c.boundary, 'vetoed')), child_id: c.child, session_sha256: digestOf(childFile)}});
  assert.notEqual(started.status, 0);
  assert.deepEqual([f.stateBytes(), f.retained(), f.listing()], [state, retained, listing]);
});

test('s_native_correction: every invalid identity refuses without fallback, state change or authority', async t => {
  const f = sFixture(t, 'IMPLEMENTATION', 's_correction_armed_implementation');
  const c = f.cap, guard = f.guard();
  assert.equal(guard.before(correctionEvent(c), f.ctx), undefined);
  const original = f.stateBytes(), listing = f.listing(), retained = f.retained(), childBoundary = f.json(c.boundary.ref);
  const value = () => {
    const state = f.knowledge();
    return {contract: 'knowledge-core-native-admission/v1', workflow_id: f.workflow, boundary: c.boundary, claim: state.correction_claim,
      dispatch_id: childBoundary.dispatch_id, role: c.role, state: childBoundary.state, owner: f.owner, tool_call_id: c.child, index: 0};
  };
  const admit = extra => bridge(f, {operation: 'lifecycle', phase: 'admitted', value: value(), ...extra});

  // Control: the exact admission replays byte-stably through the bridge.
  const control = admit({});
  assert.equal(control.status, 0, control.stderr);
  assert.equal(JSON.parse(control.stdout).published, true);
  assert.deepEqual([f.stateBytes(), f.retained(), f.listing()], [original, retained, listing]);

  const rows = [
    ['half pair: claim missing', s => { delete s.execution.project_knowledge.correction_claim; }, /exact armed and claimed tail/],
    ['half pair: boundary missing', s => { delete s.execution.project_knowledge.correction_boundary; }, /exact armed and claimed tail/],
    ['unresolved orphan without a correction pair', s => {
      delete s.execution.project_knowledge.correction_boundary; delete s.execution.project_knowledge.correction_claim; },
      /exact armed and claimed tail/],
    ['both original boundaries', s => { const x = s.execution.project_knowledge; const o = originalOf(x);
      x.outstanding_boundary = o; x.expected_review = o; }, /exactly one original boundary/],
    ['neither original boundary', s => { const x = s.execution.project_knowledge;
      delete x.outstanding_boundary; delete x.expected_review; }, /exactly one original boundary/],
    ['wrong parent claim', s => { const x = s.execution.project_knowledge; x.dispatch_claim = x.correction_claim; },
      /Persisted claim does not match outstanding boundary|differs/],
    ['wrong parent pointer', s => { const x = s.execution.project_knowledge;
      if (x.outstanding_boundary) x.outstanding_boundary = x.correction_boundary; else x.expected_review = x.correction_boundary; },
      /Persisted claim does not match outstanding boundary|differs|frontier changed/],
    ['child claim of the parent', s => { const x = s.execution.project_knowledge; x.correction_claim = x.dispatch_claim; },
      /Native correction claim differs from charged child/],
    ['dispatch identity', s => { const x = s.execution.project_knowledge;
      x.correction_lineage = {['other-' + c.parentDispatch]: x.correction_lineage[c.parentDispatch]}; },
      /Native correction differs from completed parent or charged lineage/],
    ['index', s => { s.execution.project_knowledge.correction_lineage[c.parentDispatch][0].index = 2; }, /Invalid native correction row/],
    ['correction head', s => { const x = s.execution.project_knowledge; x.correction_head = x.policy; },
      /Native correction differs from completed parent or charged lineage/],
    ['entry sequence of the original parent', s => { s.history = s.history.slice(0, -1); }, /Native lifecycle claim frontier changed/],
    ['role and state', s => { s.current_state = 'CODE_REVIEW'; }, /Native lifecycle claim frontier changed/],
    ['active agent', s => { s.active_agent = 'tester'; }, /Native lifecycle claim frontier changed/],
  ];
  for (const [label, mutate, expected] of rows) {
    const state = JSON.parse(original.toString('utf8'));
    mutate(state);
    fs.writeFileSync(f.abs(f.stateRef), JSON.stringify(state));
    const mutated = f.stateBytes();
    const result = admit({});
    assert.notEqual(result.status, 0, label);
    assert.match(result.stderr, expected, label);
    assert.deepEqual([f.stateBytes(), f.retained(), f.listing()], [mutated, retained, listing], label);
    fs.writeFileSync(f.abs(f.stateRef), original);
  }
  // Stale CAS, foreign bound owner and a conflicting immutable admission.
  for (const [label, extra, expected] of [
      ['stale CAS', {state_sha256: 'f'.repeat(64)}, /Stale runtime state|stale|differs/i],
      ['foreign bound owner', {owner: 'e'.repeat(64)}, /differs from bound owner/],
      ['conflicting admission', {value: {...value(), tool_call_id: 'other-call'}}, /Retained evidence differs: .*admitted\.json/]]) {
    const result = admit(extra);
    assert.notEqual(result.status, 0, label);
    assert.match(result.stderr, expected, label);
    assert.deepEqual([f.stateBytes(), f.retained(), f.listing()], [original, retained, listing], label);
  }
  // Start without exact admission fields, a foreign child session and a substituted marker are refused too.
  const start = extra => bridge(f, {operation: 'lifecycle', phase: 'started', value: {contract: 'knowledge-core-native-start/v1',
    admission: f.pointer(f.lifecycle(c.boundary, 'admitted')), child_id: c.child, session_sha256: digestOf(f.session(c.child, c.transcript)),
    ...extra}});
  assert.notEqual(start({admission: {ref: f.lifecycle(c.boundary, 'admitted'), sha256: '0'.repeat(64)}}).status, 0);
  assert.notEqual(start({session_sha256: 'bad'}).status, 0);
  assert.deepEqual([f.stateBytes(), f.retained(), f.listing()], [original, retained, listing]);
});

// Evidence names other than the live marker and refusal diagnostics (written by any refused publication).
const authorityListing = f => f.listing().filter(n => n !== 'core-parent-live.json' && !n.includes('rejected'));

// A started correction child whose terminal lifecycle was published through the bridge, so the genuine marker stays
// in place for cleanup probes (the guard's own terminal callback would otherwise remove it).
function terminalWithoutCallback(t, kind, name) {
  const f = sFixture(t, kind, name), c = f.cap, guard = f.guard();
  assert.equal(guard.before(correctionEvent(c), f.ctx), undefined);
  const childFile = f.session(c.child, c.transcript);
  const started = {parentToolCallId: c.child, index: 0, agent: c.role, id: c.child, sessionFile: childFile, status: 'started'};
  assert.deepEqual(quiet(() => guard.lifecycle(started)), []);
  const terminal = {contract: 'knowledge-core-native-terminal/v1', admission: f.pointer(f.lifecycle(c.boundary, 'admitted')),
    started: f.pointer(f.lifecycle(c.boundary, 'started')), child_id: c.child, session_sha256: digestOf(childFile), status: 'completed'};
  const published = bridge(f, {operation: 'lifecycle', phase: 'terminal', value: terminal});
  assert.equal(published.status, 0, published.stderr);
  return {f, c, childFile, started, guard};
}

// Every substitution below keeps the genuine invocation identifiers and echoes the substituted bytes exactly, so the
// bridge's byte comparison cannot detect it; only the complete expected parent record can.
for (const [kind, name] of [['IMPLEMENTATION', 's_correction_armed_implementation'], ['CODE_REVIEW', 's_correction_armed_code_review']]) {
  test('s_native_correction: pending-correction parent cleanup refuses every substituted ' + kind + ' marker and keeps its bytes', t => {
    const {f, c} = terminalWithoutCallback(t, kind, name);
    const genuine = f.json(f.markerRef), genuineBytes = f.bytes(f.markerRef);
    const parentClaim = f.knowledge().dispatch_claim;
    assert.equal(genuine.role, c.role);
    const variants = {
      owner: {owner: 'e'.repeat(64)}, workflow_id: {workflow_id: 'wf-foreign'}, call_id: {call_id: 'foreign-call'},
      id: {id: 'foreign-child'}, session_sha256: {session_sha256: 'd'.repeat(64)},
      contract: {contract: 'knowledge-core-parent/v2'},
      state: {state: genuine.state === 'TESTING' ? 'PLANNING' : 'TESTING'},
      entry: {entry: 'e'.repeat(64)}, 'entry null': {entry: null},
      'claim of the original parent': {claim: parentClaim}, 'claim cleared': {claim: null},
      'boundary of the original parent': {boundary: f.knowledge().outstanding_boundary ?? f.knowledge().expected_review},
      'extra field': {extra: 1},
    };
    for (const role of ['implementer', 'code_reviewer', 'tester', 'planner'])
      if (role !== c.role) variants['role ' + role] = {role};
    const state = f.stateBytes(), retained = f.retained(), listing = authorityListing(f);
    for (const [label, change] of Object.entries(variants)) {
      const value = {...genuine, ...change};
      fs.writeFileSync(f.abs(f.markerRef), JSON.stringify(value) + '\n');
      const bytes = f.bytes(f.markerRef);
      assert.notDeepEqual(bytes, genuineBytes, label);
      const result = bridge(f, {operation: 'parent-terminal', value});
      assert.notEqual(result.status, 0, label + ' must be refused: ' + result.stdout);
      assert.match(result.stderr, /Parent cleanup differs from correction invocation/, label);
      assert.deepEqual(f.bytes(f.markerRef), bytes, label);
      assert.deepEqual([f.stateBytes(), f.retained(), authorityListing(f)], [state, retained, listing], label);
    }
    // Control: the genuine marker is removed by the same request path, so the refusals above are due to the substitution.
    fs.writeFileSync(f.abs(f.markerRef), genuineBytes);
    const cleaned = bridge(f, {operation: 'parent-terminal', value: genuine});
    assert.equal(cleaned.status, 0, cleaned.stderr);
    assert.equal(JSON.parse(cleaned.stdout).published, true);
    assert.equal(f.exists(f.markerRef), false);
    assert.deepEqual([f.stateBytes(), f.retained(), authorityListing(f)], [state, retained, listing]);
  });

  test('s_native_correction: a ' + kind + ' marker substituted before the child terminal survives that callback unchanged', t => {
    const f = sFixture(t, kind, name), c = f.cap, guard = f.guard();
    const parentClaim = f.knowledge().dispatch_claim;
    assert.equal(guard.before(correctionEvent(c), f.ctx), undefined);
    const childFile = f.session(c.child, c.transcript);
    const started = {parentToolCallId: c.child, index: 0, agent: c.role, id: c.child, sessionFile: childFile, status: 'started'};
    assert.deepEqual(quiet(() => guard.lifecycle(started)), []);
    const genuine = f.bytes(f.markerRef);
    fs.writeFileSync(f.abs(f.markerRef), JSON.stringify({...JSON.parse(genuine), claim: parentClaim}) + '\n');
    const substituted = f.bytes(f.markerRef);
    const warnings = quiet(() => guard.lifecycle({...started, status: 'completed'})).join('\n');
    assert.match(warnings, /Parent cleanup differs from correction invocation|Parent cleanup requires terminal correction lifecycle|Parent marker replaced/);
    assert.deepEqual(f.bytes(f.markerRef), substituted);
    // The terminal record itself is genuine and immutable; only the substituted marker was refused.
    assert.equal(f.json(f.lifecycle(c.boundary, 'terminal')).status, 'completed');
    // The genuine marker is removed once restored, by an explicit cleanup request.
    fs.writeFileSync(f.abs(f.markerRef), genuine);
    const cleaned = bridge(f, {operation: 'parent-terminal', value: JSON.parse(genuine)});
    assert.equal(cleaned.status, 0, cleaned.stderr);
    assert.equal(f.exists(f.markerRef), false);
  });
}

test('s_native_correction: a tester correction refuses cleanup of every marker, including a fabricated matching one', t => {
  const {f, c, childFile} = terminalWithoutCallback(t, 'pre', 's_correction_armed_pre_implement_testing');
  assert.equal(c.role, 'tester');
  assert.equal(f.exists(f.markerRef), false, 'a tester correction never creates a parent marker');
  const claim = f.knowledge().correction_claim, childBoundary = f.json(c.boundary.ref);
  const fabricated = {contract: 'knowledge-core-parent/v1', workflow_id: f.workflow, owner: f.owner, state: childBoundary.state,
    role: 'tester', entry: entryOf(f.state()), claim, boundary: c.boundary, id: c.child, session_sha256: digestOf(childFile),
    call_id: c.child};
  const state = f.stateBytes(), retained = f.retained(), listing = authorityListing(f);
  for (const [label, value] of Object.entries({tester: fabricated, implementer: {...fabricated, role: 'implementer'},
      'code reviewer': {...fabricated, role: 'code_reviewer'}, 'original parent claim': {...fabricated, claim: f.knowledge().dispatch_claim}})) {
    fs.writeFileSync(f.abs(f.markerRef), JSON.stringify(value) + '\n');
    const bytes = f.bytes(f.markerRef);
    const result = bridge(f, {operation: 'parent-terminal', value});
    assert.notEqual(result.status, 0, label + ' must be refused: ' + result.stdout);
    assert.match(result.stderr, /Claimed role cannot hold a parent marker/, label);
    assert.deepEqual(f.bytes(f.markerRef), bytes, label);
    assert.deepEqual([f.stateBytes(), f.retained(), authorityListing(f)], [state, retained, listing], label);
  }
});

// Rewrites the charged child boundary (and the claim that names it) with one targeted change, then repins the
// correction pair and lineage tail to the new bytes so only that change can differ. Returns a restore function.
function repinChild(f, mutate) {
  const c = f.cap, oldClaim = f.knowledge().correction_claim;
  const saved = {state: f.stateBytes(), boundary: f.bytes(c.boundary.ref), claim: f.bytes(oldClaim.ref), listing: f.listing()};
  const child = f.json(c.boundary.ref);
  mutate(child);
  const boundaryBytes = Buffer.from(JSON.stringify(child) + '\n');
  const boundary = {ref: c.boundary.ref, sha256: hash(boundaryBytes)};
  const claimBytes = Buffer.from(JSON.stringify({...f.json(oldClaim.ref), boundary, intent_digest: child.intent_digest}) + '\n');
  const claim = {ref: oldClaim.ref, sha256: hash(claimBytes)};
  fs.writeFileSync(f.abs(boundary.ref), boundaryBytes);
  fs.writeFileSync(f.abs(claim.ref), claimBytes);
  const state = f.state(), k = state.execution.project_knowledge;
  k.correction_boundary = boundary;
  k.correction_claim = claim;
  for (const rows of Object.values(k.correction_lineage)) for (const row of rows) if (row.resolution === null) row.boundary = boundary;
  fs.writeFileSync(f.abs(f.stateRef), JSON.stringify(state));
  return {boundary, claim, restore: () => {
    fs.writeFileSync(f.abs(boundary.ref), saved.boundary);
    fs.writeFileSync(f.abs(claim.ref), saved.claim);
    fs.writeFileSync(f.abs(f.stateRef), saved.state);
    for (const n of f.listing()) if (!saved.listing.includes(n)) fs.rmSync(f.abs(f.evidenceRef + n));
  }};
}

test('s_native_correction: isolated, repinned child identities refuse inherited slot, intent and parent lifecycle drift', t => {
  const f = sFixture(t, 'IMPLEMENTATION', 's_correction_armed_implementation');
  const c = f.cap, guard = f.guard();
  assert.equal(guard.before(correctionEvent(c), f.ctx), undefined);
  const childBoundary = f.json(c.boundary.ref);
  assert.ok(childBoundary.slot_id && childBoundary.intent_digest && childBoundary.parent_lifecycle?.status === 'completed');
  const admit = r => bridge(f, {operation: 'lifecycle', phase: 'admitted', value: {contract: 'knowledge-core-native-admission/v1',
    workflow_id: f.workflow, boundary: r.boundary, claim: r.claim, dispatch_id: childBoundary.dispatch_id, role: c.role,
    state: childBoundary.state, owner: f.owner, tool_call_id: c.child, index: 0}});
  const retained = f.retained();

  // Control: a byte-different but semantically identical child, fully repinned, is accepted.
  const control = repinChild(f, child => { child.__neutral = undefined; });
  const bytes = f.stateBytes();
  const accepted = admit(control);
  assert.equal(accepted.status, 0, 'the repinning itself must be valid: ' + accepted.stderr);
  assert.deepEqual(f.stateBytes(), bytes);
  control.restore();
  assert.deepEqual(f.retained(), retained);

  const parentChain = childBoundary.parent_lifecycle;
  for (const [label, mutate] of [
      ['inherited slot differs', child => { child.slot_id = 'foreign-' + child.slot_id; }],
      ['inherited slot missing', child => { delete child.slot_id; }],
      ['intent digest differs', child => { child.intent_digest = 'a'.repeat(64); }],
      ['intent digest missing', child => { delete child.intent_digest; }],
      ['completed parent lifecycle: status rewritten', child => { child.parent_lifecycle = {...parentChain, status: 'started'}; }],
      ['completed parent lifecycle: missing', child => { delete child.parent_lifecycle; }]]) {
    const repinned = repinChild(f, mutate);
    const mutated = f.stateBytes(), listing = f.listing();
    const result = admit(repinned);
    assert.notEqual(result.status, 0, label + ' must be refused: ' + result.stdout);
    assert.match(result.stderr, /Native correction differs from completed parent or charged lineage/, label);
    assert.deepEqual([f.stateBytes(), f.listing()], [mutated, listing], label);
    repinned.restore();
    assert.deepEqual(f.retained(), retained, label);
  }
});

test('s_native_correction: a recovery-authorized parent with a stale owner epoch refuses correction publication', t => {
  const f = sFixture(t, 'IMPLEMENTATION:recovery', 's_correction_armed_implementation');
  const c = f.cap, guard = f.guard();
  assert.equal(guard.before(correctionEvent(c), f.ctx), undefined);
  const k = f.knowledge(), parentBoundary = f.json((k.outstanding_boundary ?? k.expected_review).ref), childBoundary = f.json(c.boundary.ref);
  // Fixture sanity: genuinely recovery-authorized, the original parent pins epoch 0 and no owner transfer exists.
  assert.ok(k.recovery_authority);
  assert.deepEqual([parentBoundary.owner_epoch, (k.owner_transfers ?? []).length], [0, 0]);
  assert.equal('owner_epoch' in childBoundary, false);
  const admit = () => bridge(f, {operation: 'lifecycle', phase: 'admitted', value: {contract: 'knowledge-core-native-admission/v1',
    workflow_id: f.workflow, boundary: c.boundary, claim: f.knowledge().correction_claim, dispatch_id: childBoundary.dispatch_id,
    role: c.role, state: childBoundary.state, owner: f.owner, tool_call_id: c.child, index: 0}});
  const original = f.stateBytes(), retained = f.retained(), listing = f.listing();
  // Control: the exact current epoch is admitted (byte-stable replay of the guard's own admission).
  const control = admit();
  assert.equal(control.status, 0, control.stderr);
  assert.deepEqual([f.stateBytes(), f.retained(), f.listing()], [original, retained, listing]);
  // The original parent boundary and its claim are rewritten and repinned so that only the pinned epoch differs.
  const key = k.outstanding_boundary ? 'outstanding_boundary' : 'expected_review';
  const repinParent = epoch => {
    const parent = {...parentBoundary, owner_epoch: epoch};
    const boundaryBytes = Buffer.from(JSON.stringify(parent) + '\n');
    const boundary = {ref: k[key].ref, sha256: hash(boundaryBytes)};
    const claimBytes = Buffer.from(JSON.stringify({...f.json(k.dispatch_claim.ref), boundary}) + '\n');
    const claim = {ref: k.dispatch_claim.ref, sha256: hash(claimBytes)};
    fs.writeFileSync(f.abs(boundary.ref), boundaryBytes);
    fs.writeFileSync(f.abs(claim.ref), claimBytes);
    const state = f.state();
    state.execution.project_knowledge[key] = boundary;
    state.execution.project_knowledge.dispatch_claim = claim;
    fs.writeFileSync(f.abs(f.stateRef), JSON.stringify(state));
    return f.stateBytes();
  };
  const snapshot = {state: original, boundary: f.bytes(k[key].ref), claim: f.bytes(k.dispatch_claim.ref)};
  const restore = () => {
    fs.writeFileSync(f.abs(k[key].ref), snapshot.boundary);
    fs.writeFileSync(f.abs(k.dispatch_claim.ref), snapshot.claim);
    fs.writeFileSync(f.abs(f.stateRef), snapshot.state);
  };
  // Control: repinning the current epoch is accepted, so the rewrite machinery itself is valid.
  let mutated = repinParent(0);
  let result = admit();
  assert.equal(result.status, 0, result.stderr);
  assert.deepEqual([f.stateBytes(), f.retained(), f.listing()], [mutated, retained, listing]);
  restore();
  // A parent that pinned a different epoch than the current owner lineage is refused at the frontier.
  for (const epoch of [1, 2, null]) {
    mutated = repinParent(epoch);
    result = admit();
    assert.notEqual(result.status, 0, 'epoch ' + epoch + ' must be refused: ' + result.stdout);
    assert.match(result.stderr, /Native lifecycle claim frontier changed/, 'epoch ' + epoch);
    assert.deepEqual([f.stateBytes(), f.retained(), f.listing()], [mutated, retained, listing], 'epoch ' + epoch);
    restore();
  }
});

