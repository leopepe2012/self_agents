import test from 'node:test';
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
    identity = worktree.identity_pointer(linked, wf)
    worktree.enroll(linked, wf, identity)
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

test('VP-012 occupied linked worktree isolates foreign sessions and keeps read-only work', async t => {
  const {foreign, owner, linked} = occupiedLinkedFixture(t);
  const guard = createCoreTaskGuard();
  const task = (agent, ctx) => guard.before({toolName:'task', toolCallId:'call-'+agent, input:{tasks:[{agent, task:'work'}]}}, ctx);
  await t.test('owner thinker is admitted', () => assert.equal(task('thinker', owner), undefined));
  for (const agent of ['thinker', 'uiux_designer']) {
    await t.test(`foreign ${agent} remains allowed`, () => assert.equal(task(agent, foreign), undefined));
  }
  await t.test('foreign read remains allowed', () => {
    assert.equal(guard.guardWrite({toolName:'read', input:{path:path.join(linked, 'anchor.txt')}}, foreign), undefined);
  });
  for (const agent of ['explorer', 'implementer']) {
    await t.test(`foreign ${agent} is refused`, () => assert.match(task(agent, foreign)?.reason ?? '', /use a separate linked worktree/));
  }
  await t.test('foreign edit is refused', () => {
    const verdict = guard.guardWrite({toolName:'edit', input:{path:path.join(linked, 'src/a.py')}}, foreign);
    assert.match(verdict?.reason ?? '', /use a separate linked worktree/);
  });
});

test('D05 read-only mutation-guard bypass does not repair corrupt occupant or authorize writes', t => {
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
  assert.equal(guard.guardWrite({toolName:'edit',input:{path:'anchor.txt'}},owner).block,true);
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

test('VP-038 terminal release cannot select a foreign occupant or strand its own', t => {
  const {linked,owner,f,put,identity}=occupiedLinkedFixture(t);
  const occupantRef='.agents/orchestration/runtime/.knowledge-core-worktree-occupant.json';
  const occupantPath=path.join(linked,occupantRef);
  const owned=fs.readFileSync(occupantPath);
  let calls=0;
  const guard=createCoreTaskGuard(()=>assert.fail('must not claim'),()=>assert.fail('must not bootstrap'),
    null,()=>{},(root,workflow,expected,diagnostic,operation)=>{
      assert.equal(operation,'recover-occupant');
      assert.equal(diagnostic.occupant.sha256,hash(owned));
      assert.deepEqual(diagnostic.identity,identity);
      calls++;
      fs.unlinkSync(occupantPath);
    });
  guard.bind(f.workflow,owner);
  f.state.current_state='CANCELLED';f.state.status='cancelled';
  delete f.state.execution.project_knowledge.outstanding_boundary;
  put(f.stateRef,f.state);
  fs.unlinkSync(path.join(linked,f.bindingRef));
  put(occupantRef,{workflow_id:'foreign',identity});
  const foreign=fs.readFileSync(occupantPath);
  assert.throws(()=>guard.release(f.workflow,owner),/worktree_identity_mismatch/);
  assert.deepEqual(fs.readFileSync(occupantPath),foreign);
  assert.equal(calls,0);
  fs.writeFileSync(occupantPath,owned);
  assert.equal(guard.release(f.workflow,owner).status,'released');
  assert.equal(calls,1);
  assert.equal(fs.existsSync(occupantPath),false);
});

test('VP-039 occupied linked worktree preserves foreign-edited bytes', t => {
  const {linked, foreign} = occupiedLinkedFixture(t);
  const source = path.join(linked, 'src/a.py');
  fs.mkdirSync(path.dirname(source), {recursive:true});
  fs.writeFileSync(source, 'original\n');
  const before = fs.readFileSync(source);
  const result = createCoreTaskGuard().guardWrite({toolName:'edit', input:{path:source}}, foreign);
  assert.deepEqual(fs.readFileSync(source), before);
  assert.match(result?.reason ?? '', /use a separate linked worktree/);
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

test('explicit B1 profile accepted but unknown profile rejected before claim', t => {
  const f=fixture(t), guard=createCoreTaskGuard(()=>assert.fail('dry run must not claim'));
  const k=f.state.execution.project_knowledge;
  k.contract_profile='knowledge-core/b1-v1';
  f.put(f.stateRef,f.state);
  assert.equal(guard.before(f.event,f.ctx,{commit:false}),undefined);
  k.contract_profile='unknown';
  f.put(f.stateRef,f.state);
  assert.equal(guard.before(f.event,f.ctx,{commit:false}).block,true);
});

test('explicit F profile accepted by the native guard and never mixes native or retry identity', t => {
  const f=fixture(t), guard=createCoreTaskGuard(()=>assert.fail('dry run must not claim'));
  const k=f.state.execution.project_knowledge;
  k.contract_profile='knowledge-core/flex-v1';
  f.put(f.stateRef,f.state);
  assert.equal(guard.before(f.event,f.ctx,{commit:false}),undefined);
  // F cannot carry Harness/native ownership fields.
  k.worktree_identity={ref:'.agents/orchestration/runtime/wf-test-evidence/core-worktree-identity.json',
                       sha256:'a'.repeat(64)};
  f.put(f.stateRef,f.state);
  const native=guard.before(f.event,f.ctx,{commit:false});
  assert.equal(native.block,true);
  // F cannot carry B-family retry accounting either.
  delete k.worktree_identity;
  k.retry_policy={};
  f.put(f.stateRef,f.state);
  assert.equal(guard.before(f.event,f.ctx,{commit:false}).block,true);
  // Tester-retirement evidence is F-only, never admitted on an unprofiled lane.
  delete k.retry_policy;
  delete k.contract_profile;
  k.tester_open={};
  f.put(f.stateRef,f.state);
  assert.equal(guard.before(f.event,f.ctx,{commit:false}).block,true);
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
  // F and B3 lanes must not accept S-only fields.
  k.contract_profile='knowledge-core/flex-v1';
  delete k.retry_policy;delete k.retry_policy_ref;
  f.put(f.stateRef,f.state);
  assert.equal(guard.before(f.event,f.ctx,{commit:false}).block,true);
  k.contract_profile='knowledge-core/flex-v3';
  f.put(f.stateRef,f.state);
  assert.equal(guard.before(f.event,f.ctx,{commit:false}).block,true);
});

test('VP-024 guard accepts the harness raw profile with verified worktree identity', t => {
  const {f,owner}=occupiedLinkedFixture(t);
  const guard=createCoreTaskGuard(()=>assert.fail('dry run must not claim'));
  guard.bind(f.workflow,owner);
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

test('durable detach head clears reconstructed selection without removing binding', t => {
  const f=fixture(t);
  const guard=createCoreTaskGuard(()=>assert.fail('must not claim'));
  const ordinary={...f.event,input:{agent:'implementer',task:'ordinary'}};
  assert.equal(guard.before(ordinary,f.ctx)?.block,true);
  const proof=guard.detachProof(f.workflow,f.ctx);
  const session=sessionIdentity(f.root,f.sessionFile);
  publishSelection(f.root,f.sessionFile,f.workflow,'detach',[proof],null);
  assert.equal(selectionHead(f.root,session.session_sha256).value.action,'detach');
  const reopened=createCoreTaskGuard(()=>assert.fail('must not claim'));
  assert.match(reopened.before(ordinary,f.ctx)?.reason,/detached unresolved worktree/);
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

test('missing binding retains durable selection until terminal release is proven', async t => {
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
      if(condition==='verified release') assert.equal(result,undefined);
      else assert.equal(result?.block,true);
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

test('B3 guard rejects legacy mix and policy snapshot mismatch before claim', t => {
  const f=fixture(t);
  const k=f.state.execution.project_knowledge;
  const guard=createCoreTaskGuard(()=>{throw Error('must not claim invalid profile');});
  k.retry_policy={contract:'knowledge-core-retry-policy/v1',workflow_id:f.workflow,
    workflow_name:f.state.workflow_name,knowledge_policy:k.policy,effective:{max_execution_attempts:2}};
  f.put(f.stateRef,f.state);
  assert.equal(guard.before(f.event,f.ctx,{commit:false}).block,true);
  k.contract_profile='knowledge-core/b3-v1';
  k.retry_policy_ref=f.put('.agents/orchestration/runtime/'+f.workflow+'-evidence/core-retry-policy.json',k.retry_policy);
  k.retry_policy.effective.max_execution_attempts=3;
  f.put(f.stateRef,f.state);
  assert.equal(guard.before(f.event,f.ctx,{commit:false}).block,true);
});


test('B4 planner window requires exact native marker and correlates completion', t => {
  const f=fixture(t);
  execFileSync('git',['init','-q'],{cwd:f.root});
  fs.writeFileSync(path.join(f.root,'.git/info/exclude'),'.agents/orchestration/runtime/\n');
  f.state.current_state='PLANNING'; f.state.active_agent='planner'; f.state.history=[];
  const k=f.state.execution.project_knowledge;
  delete k.outstanding_boundary; delete k.intent;
  k.contract_profile='knowledge-core/b4-v1';
  k.retry_policy={contract:'knowledge-core-retry-policy/v1',workflow_id:f.workflow,
    workflow_name:f.state.workflow_name,knowledge_policy:k.policy};
  k.retry_policy_ref=f.put('.agents/orchestration/runtime/'+f.workflow+'-evidence/core-retry-policy.json',k.retry_policy);
  const prefix='.agents/orchestration/runtime/'+f.workflow+'-evidence/';
  const owner=hash(Buffer.from(fs.realpathSync.native(f.sessionFile)));
  const window=f.put(prefix+'core-plan-window-fixture.json',{contract:'knowledge-plan-control-window/v1',
    workflow_id:f.workflow,dispatch_id:'planner-1',native_owner:owner,policy:k.policy,
    declaration:{state:'PLANNING',entry_sequence:0}});
  k.plan_control_window=window;
  f.put(f.stateRef,f.state);
  const deny=createCoreTaskGuard(()=>{throw Error('planner must not claim production boundary');},
    undefined,undefined,undefined,undefined,()=>{throw Error('writer disabled');});
  const guard=createCoreTaskGuard(()=>{throw Error('planner must not claim production boundary');},
    undefined,undefined,undefined,undefined,(root,workflow,ref,stateHash,actualOwner)=>{
      assert.equal(root,f.root);assert.equal(workflow,f.workflow);assert.deepEqual(ref,window);
      assert.equal(stateHash,hash(fs.readFileSync(path.join(root,f.stateRef))));
      assert.equal(actualOwner,owner);
    });
  guard.bind(f.workflow,f.ctx);
  const item=f.event.input.tasks[0];item.agent='planner';item.task='Assignment';
  assert.equal(guard.before(f.event,f.ctx,{commit:false}).block,true);
  item.task+='\nKNOWLEDGE_PLAN_CONTROL planner-1 '+window.sha256;
  assert.equal(deny.before(f.event,f.ctx).block,true);
  assert.equal(guard.before(f.event,f.ctx,{commit:false}),undefined);
  assert.equal(guard.before(f.event,f.ctx),undefined);
  assert.equal(guard.before(f.event,f.ctx).block,true);
  const base=prefix+'core-plan-lifecycle-'+window.sha256;
  const read=phase=>JSON.parse(fs.readFileSync(path.join(f.root,base+'-'+phase+'.json'),'utf8'));
  const child=path.join(f.root,'planner-child.jsonl');fs.writeFileSync(child,'{}\n');
  const event={parentToolCallId:'call-1',index:0,agent:'planner',id:'planner-child',sessionFile:child};
  guard.lifecycle({...event,status:'completed'});
  assert.equal(fs.existsSync(path.join(f.root,base+'-terminal.json')),false);
  guard.lifecycle({...event,status:'started'});
  assert.equal(read('started').child_id,'planner-child');
  guard.lifecycle({...event,id:'other-child',status:'completed'});
  assert.equal(fs.existsSync(path.join(f.root,base+'-terminal.json')),false);
  const restarted=createCoreTaskGuard();
  restarted.attach(f.ctx);
  restarted.lifecycle({...event,status:'completed'});
  assert.equal(read('terminal').status,'completed');
  assert.deepEqual(read('admitted').window,window);
  assert.equal(guard.before(f.event,f.ctx).block,true);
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

const EXACT_FOREIGN = 'Knowledge core candidate: foreign or retired owner; use a separate linked worktree or authorized recovery';
const EXACT_OCCUPIED = 'Knowledge core candidate: occupied worktree; use a separate linked worktree';

test('VP-010 unbound foreign session is refused by the occupant pre-check and read-only use stays allowed', t => {
  const {linked, foreign, f} = occupiedLinkedFixture(t);
  const guard = createCoreTaskGuard(() => assert.fail('must not claim'));
  const before = fs.readFileSync(path.join(linked, f.stateRef));
  const edit = guard.guardWrite({toolName:'edit', input:{path:path.join(linked,'src/a.py')}}, foreign);
  const marked = {toolName:'task', toolCallId:'foreign-call',
    input:{tasks:[{agent:'implementer', task:'Assignment\nKNOWLEDGE_CORE_BOUNDARY d1 '+f.boundary.sha256}]}};
  const dry = guard.before(marked, foreign, {commit:false});
  const commit = guard.before(marked, foreign);
  const readWrite = guard.guardWrite({toolName:'read', input:{path:path.join(linked,'anchor.txt')}}, foreign);
  const readBefore = guard.before({toolName:'read', toolCallId:'foreign-read',
    input:{path:path.join(linked,'anchor.txt')}}, foreign);
  const observed = JSON.stringify({edit, dry, commit, readWrite, readBefore});
  assert.equal(edit?.block, true, 'foreign edit must be blocked: ' + observed);
  assert.equal(edit.reason, EXACT_OCCUPIED, observed);
  assert.equal(dry?.block, true, 'foreign marked task dry run must be blocked: ' + observed);
  assert.equal(dry.reason, EXACT_OCCUPIED, observed);
  assert.equal(commit?.block, true, 'foreign marked task must be blocked: ' + observed);
  assert.equal(commit.reason, EXACT_OCCUPIED, observed);
  assert.equal(readWrite, undefined, 'foreign read must stay allowed: ' + observed);
  assert.equal(readBefore, undefined, 'foreign read must stay allowed: ' + observed);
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

test('VP-008 one task event admits the effective owner and verifies worktree once', t => {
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
  assert.equal(plainCounts.counts.git, 3);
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
  assert.equal(counts.counts.git, 3);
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

test('VP-009 the memo does not cross events, ignores changed bytes and never caches failures', t => {
  const f = enrolledFixture(t);
  const runner = claimRunnerFor(f);
  const guard = createCoreTaskGuard(runner);
  guard.bind(f.workflow, f.original);
  const transfer = runFixture('transfer', {root:f.root, workflow:f.workflow, nextSession:f.nextSession});
  assert.equal(transfer.rc, 0);
  guard.bind(f.workflow, f.next);
  const pointer = f.readState().execution.project_knowledge.outstanding_boundary;

  const first = countSpawns(() => guard.guardWrite({toolName:'bash', input:{command:'true'}}, f.next));
  const second = countSpawns(() => guard.guardWrite({toolName:'bash', input:{command:'true'}}, f.next));
  assert.equal(first.counts.git, 3);
  assert.equal(second.counts.git, 3);

  const event = markedEvent(f, pointer, 'byte-call');
  assert.equal(guard.guardWrite(event, f.next), undefined);
  const changed = f.readState();
  changed.metadata = {...changed.metadata, byte_change: 'between phases'};
  f.writeState(changed);
  const recheck = countSpawns(() => ({verdict: guard.before(event, f.next, {commit:false})}));
  assert.equal(recheck.verdict, undefined);
  assert.equal(recheck.counts.git, 3);

  const occupantPath = path.join(f.root, '.agents/orchestration/runtime/.knowledge-core-worktree-occupant.json');
  const occupant = fs.readFileSync(occupantPath);
  const broken = JSON.parse(occupant.toString('utf8'));
  broken.identity = {...broken.identity, sha256: '0'.repeat(64)};
  fs.writeFileSync(occupantPath, canonical(broken));
  const failedEvent = markedEvent(f, pointer, 'failed-call');
  const firstTry = countSpawns(() => ({verdict: guard.guardWrite(failedEvent, f.next)}));
  assert.equal(firstTry.verdict?.block, true);
  assert.match(firstTry.verdict.reason, /worktree_identity_mismatch/);
  assert.equal(firstTry.counts.git, 3);
  const secondTry = countSpawns(() => ({verdict: guard.before(failedEvent, f.next, {commit:false})}));
  assert.equal(secondTry.verdict?.block, true);
  assert.match(secondTry.verdict.reason, /worktree_identity_mismatch/);
  assert.equal(secondTry.counts.git, 3);
  assert.equal(runner.count(), 0);
  fs.writeFileSync(occupantPath, occupant);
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
