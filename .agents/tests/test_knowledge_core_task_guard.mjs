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
  f.state.execution.project_knowledge.recovery_authority = f.put('.agents/orchestration/runtime/wf-test-evidence/authority.json', {fixture:true});
  f.put(f.stateRef, f.state);
  const guard = createCoreTaskGuard(() => assert.fail('must not claim'));
  guard.bind(f.workflow, f.ctx);
  const verdict = guard.before(f.event, f.ctx);
  assert.equal(verdict.block, true);
  assert.match(verdict.reason, /outstanding boundary differs/);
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

test('bound ordinary direct writes are refused without blocking unrelated artifact writes',t=>{
  const f=fixture(t);
  const guard=createCoreTaskGuard();
  guard.bind(f.workflow,f.ctx);
  for(const ref of [f.stateRef,f.bindingRef,LEGACY_BINDING,LEGACY_LEASE])
    assert.equal(guard.guardWrite({toolName:'write',input:{path:ref}},f.ctx).block,true);
  assert.equal(guard.guardWrite({toolName:'edit',input:{path:'src/a.py'}},f.ctx),undefined);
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
