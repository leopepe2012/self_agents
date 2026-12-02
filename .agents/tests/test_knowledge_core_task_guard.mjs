import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import crypto from 'node:crypto';
import { execFileSync } from 'node:child_process';
import { createCoreTaskGuard, coreNestedReason, reserveCoreWriter, releaseCoreWriter } from '../scripts/knowledge-core-task-guard.mjs';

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
    state_ref:stateRef,workspace:fs.realpathSync(root),session_sha256:hash(Buffer.from(fs.realpathSync(sessionFile)))});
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
    state_ref:f.stateRef, workspace:fs.realpathSync(linked), session_sha256:hash(Buffer.from(fs.realpathSync(ownerSession)))});
  const foreignSession = path.join(linked, 'foreign.jsonl');
  fs.writeFileSync(foreignSession, '{}\n');
  const foreign = {cwd:linked, agent:{kind:'main'}, sessionManager:{getSessionFile:()=>foreignSession}};
  const owner = {cwd:linked, agent:{kind:'main'}, sessionManager:{getSessionFile:()=>ownerSession}};
  return {linked, foreign, owner, f, put, identity};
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
    native_owner:hash(Buffer.from(fs.realpathSync(owner.sessionManager.getSessionFile())))});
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

test('unrelated unmarked task is admitted while another workflow binding, lease and non-terminal runtime exist', t => {
  const f = fixture(t);
  f.put(LEGACY_LEASE,{contract:'knowledge-core-worktree-lease/v1',workflow_id:f.workflow,boundary:f.boundary});
  const other=path.join(f.root,'other.jsonl');
  fs.writeFileSync(other,'{}\n');
  const otherCtx={...f.ctx,sessionManager:{getSessionFile:()=>other}};
  const guard=createCoreTaskGuard(()=>assert.fail('must not claim'));
  const ordinary={...f.event,input:{agent:'implementer',task:'ordinary task'}};
  assert.equal(guard.before(ordinary,otherCtx),undefined);
  assert.equal(guard.before(ordinary,f.ctx),undefined);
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

test('retained owner_epoch provenance still refuses a boundary that disagrees with the transfer lineage', t => {
  const f = fixture(t);
  const guard = createCoreTaskGuard(() => assert.fail('must not claim'));
  guard.bind(f.workflow, f.ctx);
  f.state.execution.project_knowledge.recovery_authority = f.put('.agents/orchestration/runtime/wf-test-evidence/authority.json', {fixture:true});
  f.put(f.stateRef, f.state);
  const verdict = guard.before(f.event, f.ctx);
  assert.equal(verdict.block, true);
  assert.match(verdict.reason, /verified owner lineage unavailable|outstanding boundary differs/);
  assert.throws(()=>guard.bind(f.workflow,f.ctx), /verified owner lineage unavailable/);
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
  const owner=hash(Buffer.from(fs.realpathSync(f.sessionFile)));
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
