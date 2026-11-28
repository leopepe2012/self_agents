import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import crypto from 'node:crypto';
import { execFileSync } from 'node:child_process';
import { createCoreTaskGuard, coreNestedReason, reserveCoreWriter, releaseCoreWriter } from '../scripts/knowledge-core-task-guard.mjs';

const hash = bytes => crypto.createHash('sha256').update(bytes).digest('hex');
function fixture(t) {
  const root = fs.mkdtempSync(path.join(os.tmpdir(), 'core-task-'));
  t.after(() => fs.rmSync(root, { recursive: true, force: true }));
  const dir = '.agents/orchestration/runtime/';
  const workflow = 'wf-test';
  const stateRef = dir + workflow + '.json';
  const leaseRef = dir + '.knowledge-core-worktree-lease.json';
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
  const lease = { contract: 'knowledge-core-worktree-lease/v1', workflow_id: workflow, boundary };
  put(leaseRef, lease);
  const sessionFile=path.join(root,'main.jsonl');
  fs.writeFileSync(sessionFile,'{}\n');
  const ctx = { cwd: root, agent: { kind: 'main' }, sessionManager: { getSessionFile: () => sessionFile } };
  const bindingRef=dir+'.knowledge-core-session-binding.json';
  const bind=()=>put(bindingRef,{contract:'knowledge-core-session-binding/v1',workflow_id:workflow,
    state_ref:stateRef,workspace:fs.realpathSync(root),session_sha256:hash(Buffer.from(fs.realpathSync(sessionFile)))});
  bind();
  const event = { toolName: 'task', toolCallId: 'call-1', input: { tasks: [
    { agent: 'implementer', task: 'Assignment\nKNOWLEDGE_CORE_BOUNDARY d1 ' + boundary.sha256 }
  ] } };
  return { root, state, stateRef, leaseRef, put, ctx, event, boundary, workflow, bindingRef, bind, sessionFile };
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

test('missing marker, wrong role, nested or mixed task fail closed', t => {
  const f = fixture(t);
  const guard = createCoreTaskGuard(() => assert.fail('must not claim'));
  const attempt = (items, ctx=f.ctx) => guard.before({ ...f.event, input: { tasks: items } }, ctx);
  const item = f.event.input.tasks[0];
  assert.equal(attempt([{ ...item, task: 'Assignment' }]).block, true);
  assert.equal(attempt([{ ...item, agent: 'tester' }]).block, true);
  assert.equal(attempt([item], { ...f.ctx, agent: { kind: 'sub' } }).block, true);
  assert.equal(attempt([item, item]).block, true);
});

test('missing arm and marker cannot bypass bound or unbound candidate', t => {
  const f = fixture(t);
  fs.unlinkSync(path.join(f.root, f.leaseRef));
  const guard = createCoreTaskGuard(() => assert.fail('must not claim'));
  const ordinary={...f.event,input:{agent:'implementer',task:'ordinary task'}};
  assert.equal(guard.before(ordinary,f.ctx).block,true);
  fs.unlinkSync(path.join(f.root,f.bindingRef));
  assert.equal(guard.before(ordinary,f.ctx).block,true);
  f.state.workflow_definition_version=5;
  f.put(f.stateRef,f.state);
  assert.equal(guard.before(ordinary,f.ctx),undefined);
  assert.equal(guard.before(f.event,f.ctx).block,true);
});
test('different actual main session cannot consume another workflow lease', t=>{
  const f=fixture(t);
  const other=path.join(f.root,'other.jsonl');
  fs.writeFileSync(other,'{}\n');
  const guard=createCoreTaskGuard(()=>assert.fail('must not claim'));
  assert.equal(guard.before(f.event,{...f.ctx,sessionManager:{getSessionFile:()=>other}}).block,true);
});
test('fresh explicit bind calls bootstrap and admits only current support role', t=>{
  const f=fixture(t);
  fs.unlinkSync(path.join(f.root,f.bindingRef));
  fs.unlinkSync(path.join(f.root,f.leaseRef));
  f.state.current_state='QUICK_ANALYSIS';
  f.state.active_agent='req_analyzer';
  delete f.state.execution.project_knowledge.intent;
  delete f.state.execution.project_knowledge.outstanding_boundary;
  f.put(f.stateRef,f.state);
  let boot=0;
  const guard=createCoreTaskGuard(()=>assert.fail('must not claim'),()=>{boot++},root=>path.join(root,f.bindingRef));
  assert.equal(guard.bind(f.workflow,f.ctx).status,'bound');
  assert.equal(guard.bind(f.workflow,f.ctx).status,'already_bound');
  assert.equal(boot,1);
  assert.equal(guard.before({...f.event,input:{agent:'req_analyzer',task:'analysis'}},f.ctx),undefined);
  assert.equal(guard.before({...f.event,input:{agent:'worker',task:'write'}},f.ctx).block,true);
  const restarted=createCoreTaskGuard(()=>assert.fail('must not claim'));
  assert.equal(restarted.before({...f.event,input:{agent:'req_analyzer',task:'analysis'}},f.ctx),undefined);
});

test('claim publication failure remains blocked and preserves lease', t => {
  const f = fixture(t);
  const guard = createCoreTaskGuard(() => { throw new Error('CAS refused'); });
  assert.equal(guard.before(f.event, f.ctx).block, true);
  assert.ok(fs.existsSync(path.join(f.root, f.leaseRef)));
});

test('binding release requires same owner, verified terminal history and free lease',t=>{
  const f=fixture(t);
  let audits=0;
  const guard=createCoreTaskGuard(()=>assert.fail('must not claim'),()=>assert.fail('must not bootstrap'),
    root=>path.join(root,f.bindingRef),()=>{audits++},(root,workflow,expected,diagnostic)=>{
      assert.equal(diagnostic.state_sha256,expected);
      assert.equal(diagnostic.binding.sha256,hash(fs.readFileSync(path.join(root,f.bindingRef))));
      fs.unlinkSync(path.join(root,f.bindingRef));
    });
  assert.throws(()=>guard.release(f.workflow,f.ctx),/terminal/);
  fs.unlinkSync(path.join(f.root,f.leaseRef));
  f.state.current_state='DEFERRED';f.state.status='deferred';
  assert.throws(()=>guard.release(f.workflow,f.ctx));
  delete f.state.execution.project_knowledge.outstanding_boundary;
  f.put(f.stateRef,f.state);
  const other=path.join(f.root,'other.jsonl');fs.writeFileSync(other,'{}\n');
  assert.throws(()=>guard.release(f.workflow,{...f.ctx,sessionManager:{getSessionFile:()=>other}}),/bound main/);
  assert.equal(guard.release(f.workflow,f.ctx).status,'released');
  assert.equal(audits,1);
  assert.equal(fs.existsSync(path.join(f.root,f.bindingRef)),false);
  assert.equal(guard.before({...f.event,input:{agent:'implementer',task:'DIRECT'}},f.ctx),undefined);
});

test('bound ordinary direct writes are refused without blocking unrelated artifact writes',t=>{
  const f=fixture(t);
  const guard=createCoreTaskGuard();
  for(const ref of [f.stateRef,f.bindingRef,f.leaseRef])
    assert.equal(guard.guardWrite({toolName:'write',input:{path:ref}},f.ctx).block,true);
  assert.equal(guard.guardWrite({toolName:'edit',input:{path:'src/a.py'}},f.ctx),undefined);
});

test('native started parent permits only scoped nested delegation, never a foreign or ended parent',t=>{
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
  assert.equal(guard.before(nested,ctx).block,true);
  const started={parentToolCallId:'call-1',index:0,agent:'implementer',id:agent.id,sessionFile,status:'started'};
  guard.lifecycle({...started,parentToolCallId:'foreign'});
  assert.equal(guard.before(nested,ctx).block,true);
  guard.lifecycle(started);
  assert.equal(guard.before(nested,ctx),undefined);
  assert.equal(guard.before(nested,{...ctx,agent:{...agent,id:'foreign'}}).block,true);
  const envelope={delegation_id:'worker1',parent:{id:agent.id,role:agent.name},child:{role:'worker'},runtime_state_ref:f.stateRef,
    mutation_boundary:{write_intent:'production',ownership:'approved_production',baseline_required:true,
      workspace_baseline_ref:'.agents/orchestration/runtime/wf-test-evidence/baseline.json',allowed_paths:['src/a.py']}};
  assert.equal(coreNestedReason(f.root,agent,sessionFile,envelope),undefined);
  assert.match(coreNestedReason(f.root,agent,sessionFile,{...envelope,mutation_boundary:{...envelope.mutation_boundary,allowed_paths:['src/other.py']}}),/not inside/);
  const child={kind:'sub',depth:2,id:'actual-parent.worker1',parentId:agent.id,name:'worker'};
  assert.match(coreNestedReason(f.root,child,null,envelope),/reservation required/);
  assert.equal(reserveCoreWriter(f.root,agent,sessionFile,envelope,child.id,'nested-call'),true);
  assert.equal(coreNestedReason(f.root,child,null,envelope),undefined);
  for(const toolName of ['write','edit','bash','mcp_mutate','task'])
    assert.equal(guard.guardWrite({toolName,input:{path:'src/a.py'}},ctx).block,true);
  assert.equal(guard.guardWrite({toolName:'read',input:{path:'src/a.py'}},ctx),undefined);
  assert.equal(guard.guardWrite({toolName:'edit',input:{path:'src/a.py'}},{...ctx,agent:child}),undefined);
  assert.throws(()=>reserveCoreWriter(f.root,agent,sessionFile,envelope,child.id,'another-call'),/remains reserved/);
  guard.lifecycle({...started,status:'completed'});
  assert.equal(guard.before(nested,ctx).block,true);
  assert.match(coreNestedReason(f.root,child,null,envelope),/started core parent required/);
  const terminal={agent:'worker',id:child.id,parentToolCallId:'nested-call',status:'completed'};
  assert.equal(releaseCoreWriter(f.root,{...terminal,parentToolCallId:'foreign'}),false);
  const markerRef='.agents/orchestration/runtime/'+f.workflow+'-evidence/core-delegated-writer-live.json';
  const markerHash=hash(fs.readFileSync(path.join(f.root,markerRef)));
  assert.equal(releaseCoreWriter(f.root,terminal),true);
  const receiptRef='.agents/orchestration/runtime/'+f.workflow+'-evidence/core-writer-terminal-'+markerHash+'.json';
  const receipt=JSON.parse(fs.readFileSync(path.join(f.root,receiptRef),'utf8'));
  assert.equal(receipt.status,'completed');
  assert.equal(receipt.marker.sha256,markerHash);
  assert.equal(receipt.reservation.child_id,child.id);
  assert.equal(releaseCoreWriter(f.root,terminal),false);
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

test('externally signed owner transfer revokes original task admission', t => {
  const f=fixture(t),folder='.agents/orchestration/runtime/'+f.workflow+'-evidence/';
  const original=JSON.parse(fs.readFileSync(path.join(f.root,f.bindingRef),'utf8'));
  const pair=crypto.generateKeyPairSync('ed25519');
  const publicKey=pair.publicKey.export({format:'der',type:'spki'}).toString('base64');
  original.recovery_public_key_sha256=hash(Buffer.from(publicKey));
  f.put(f.bindingRef,original);
  const next=path.join(f.root,'new-main.jsonl');
  fs.writeFileSync(next,'{}\n');
  const newOwner=hash(Buffer.from(fs.realpathSync(next)));
  const k=f.state.execution.project_knowledge;
  k.recovery_authority=f.put(folder+'authority.json',{contract:'knowledge-core-recovery-authority/v1',
    workflow_id:f.workflow,initial_owner:original.session_sha256,
    binding_sha256:hash(fs.readFileSync(path.join(f.root,f.bindingRef))),
    public_key:publicKey});
  const statement={contract:'knowledge-core-owner-retirement/v1',workflow_id:f.workflow,
    authority:k.recovery_authority,binding_sha256:hash(fs.readFileSync(path.join(f.root,f.bindingRef))),
    previous_transfer:null,old_owner:original.session_sha256,new_owner:newOwner,boundary_count:0,
    boundary:null,all_execution_stopped:true,restart_prevented:true};
  const raw=Buffer.from(JSON.stringify(statement));
  const env={statement:raw.toString('base64'),signature:crypto.sign(null,raw,pair.privateKey).toString('base64')};
  k.owner_transfers=[f.put(folder+'retirement.json',env)];
  const originalBoundary=JSON.parse(fs.readFileSync(path.join(f.root,f.boundary.ref),'utf8'));
  const nextBoundary=f.put(folder+'new-boundary.json',{...originalBoundary,native_owner:newOwner,owner_epoch:1});
  k.outstanding_boundary=nextBoundary;
  f.put(f.leaseRef,{contract:'knowledge-core-worktree-lease/v1',workflow_id:f.workflow,boundary:nextBoundary});
  f.event.input.tasks[0].task='Assignment\nKNOWLEDGE_CORE_BOUNDARY d1 '+nextBoundary.sha256;
  f.put(f.stateRef,f.state);
  const guard=createCoreTaskGuard();
  assert.match(guard.before(f.event,f.ctx,{commit:false}).reason,/not the bound core owner/);
  assert.equal(guard.before(f.event,{...f.ctx,sessionManager:{getSessionFile:()=>next}},{commit:false}),undefined);
  assert.equal(guard.guardWrite({toolName:'write',input:{path:'src/a.py'}},f.ctx).block,true);
  k.owner_transfers=[f.put(folder+'forged.json',{...env,signature:Buffer.alloc(64).toString('base64')})];
  f.put(f.stateRef,f.state);
  assert.match(guard.before(f.event,{...f.ctx,sessionManager:{getSessionFile:()=>next}},{commit:false}).reason,/signature invalid/);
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
  fs.unlinkSync(path.join(f.root,f.leaseRef));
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
