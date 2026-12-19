import assert from 'node:assert/strict';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { test } from 'node:test';
import { createKnowledgeGuard } from '../scripts/knowledge-native-guard.mjs';
import { newLedger, registerInventory, saveLedger, loadLedger, recordNativeDispatches, recordNativeChildLifecycle } from '../scripts/advisor-reconciliation-core.mjs';

function fixture(t, beforePreflight = null, beforeEnrollment = null) {
  const root = fs.mkdtempSync(path.join(os.tmpdir(), 'knowledge-native-'));
  t.after(() => fs.rmSync(root, { recursive: true, force: true }));
  const id = 'WF_H';
  const main = path.join(root, 'main.jsonl');
  fs.writeFileSync(main, '{}\n');
  const rel = '.agents/orchestration/runtime/' + id + '-evidence/knowledge-native.json';
  const state = {workflow_id: id, workflow_name: 'wf_quick_update', current_state: 'IMPLEMENTATION',
    status: 'running', execution: {advisor_reconciliation: {mode:'checkpoint'}, project_knowledge: {
      mode:'knowledge-v2-pilot', native_guard:rel, intent:{sha256:'a'.repeat(64)}, results:[]}}};
  const ledger = newLedger(id);
  registerInventory(ledger, {sessions_root:root, expected_dispatch_ids:[], sessions:[
    {session_id:'main1',kind:'main',role:'main',session_file:'main.jsonl',advisor_state:'disabled'}]});
  saveLedger(root, ledger);
  fs.writeFileSync(path.join(root,'.agents/orchestration/runtime',id+'.json'),JSON.stringify(state));
  const ctx = {cwd:root,agent:{kind:'main'},sessionManager:{getSessionFile:()=>main}};
  const z = {string:()=>({regex(){return this},min(){return this},max(){return this}}),enum:()=>({}),object:x=>x};
  let tool; const phases=[];
  const guard = createKnowledgeGuard({zod:z,registerTool:t=>tool=t}, (_root,_id,phase)=>{
    phases.push(phase);
    if (phase === 'native-enrollment-check') beforeEnrollment?.();
    if (phase === 'preflight') {
      beforePreflight?.(root, rel);
      return {outcome:'ready',boundary_baseline:{contract:'knowledge-baseline/v2',head:'a'.repeat(40),entries:{}}};
    }
    return {outcome:'verified',findings:[]};
  });
  const arm = () => tool.execute('tool',{workflow_id:id,dispatch_id:'d1',role:'implementer'},null,null,ctx);
  const call = (items=[{agent:'implementer',task:'Implement'}]) =>
    guard.before({toolCallId:'tool-1',input:{tasks:items}},ctx,ledger,state);
  const journal = () => JSON.parse(fs.readFileSync(path.join(root,rel),'utf8'));
  const childFile = path.join(root, 'child.jsonl');
  fs.writeFileSync(childFile, '{}\n');
  const lifecycle = (status, changes={}) => ({parentToolCallId:'tool-1',index:0,agent:'implementer',
    id:'child-1',status,sessionFile:childFile,...changes});
  const corroborate = event => {
    const current = loadLedger(root,id);
    recordNativeDispatches(current,'tool-1',[{agent:'implementer'}]);
    const result = recordNativeChildLifecycle(current,event);
    saveLedger(root,current);
    return result;
  };
  return {guard,root,id,state,ledger,ctx,arm,call,journal,phases,lifecycle,corroborate,rel};
}

test('native serialized boundary requires arm, captures before dispatch, records terminal lifecycle', async t=>{
  const f=fixture(t);
  assert.equal(f.call().block,true);
  assert.equal((await f.arm()).isError,undefined);
  assert.equal(f.call([{agent:'implementer',task:'one'},{agent:'tester',task:'two'}]).block,true);
  assert.equal(f.call(),undefined);
  assert.deepEqual(f.phases,['native-enrollment-check','verify','preflight']);
  const entry=f.journal().entries[0];
  assert.equal(entry.status,'expected');
  assert.equal(entry.dispatch_id,'d1');
  assert.match(entry.native_id,/^native_[0-9a-f]{32}$/);
  assert.ok(fs.existsSync(path.join(f.root,entry.baseline.ref)));
  const terminal=f.lifecycle('completed');
  f.guard.lifecycle(terminal);
  assert.equal(f.journal().entries[0].status,'expected'); // no durable inventory yet
  const started=f.lifecycle('started');
  assert.equal(f.corroborate(started).status,'registered');
  f.guard.lifecycle(started);
  assert.equal(f.journal().entries[0].status,'started');
  assert.equal(f.corroborate(terminal).status,'registered');
  f.guard.lifecycle({...terminal,id:'other-child'});
  assert.equal(f.journal().entries[0].status,'started');
  f.guard.lifecycle(terminal);
  assert.equal(f.journal().entries[0].status,'completed');
  assert.equal(f.call().block,true);
});

test('definition refusal precedes legacy native journal creation', async t=>{
  const f=fixture(t,null,()=>{throw new Error('stale workflow definition');});
  assert.equal((await f.arm()).isError,true);
  assert.deepEqual(f.phases,['native-enrollment-check']);
  assert.equal(fs.existsSync(path.join(f.root,f.rel)),false);
});

test('unrelated v1 flow does not run Python; nested native task refuses',async t=>{
  const f=fixture(t);
  const legacy={...f.state,execution:{}};
  assert.equal(f.guard.before({input:{agent:'tester'}},f.ctx,f.ledger,legacy),undefined);
  assert.deepEqual(f.phases,[]);
  await f.arm();
  const child={...f.ctx,agent:{kind:'sub'}};
  assert.equal(f.guard.before({input:{agent:'tester'}},child,f.ledger,f.state).block,true);
});

test('v6 native adoption is separately approved, staged and never initializes a journal', async t => {
  const f = fixture(t);
  const k = f.state.execution.project_knowledge;
  f.state.workflow_definition_version = 6;
  k.mode = 'knowledge-v2';
  k.adoption_ref = 'workflow-definition:6/default-knowledge-v2';
  assert.equal(f.call().block, true);
  assert.equal(f.phases.length, 0);
  k.native_adoption_ref = 'native-approved';
  f.state.execution.advisor_reconciliation.approval_ref = 'advisor-approved';
  f.state.execution.advisor_reconciliation.ledger_ref = '.agents/orchestration/runtime/' + f.id + '-evidence/advisor-concerns.json';
  f.state.approval = {knowledge_native_approval_ref:'native-approved', advisor_checkpoint_approval_ref:'advisor-approved'};
  assert.match(f.call().reason, /staged/);
  fs.writeFileSync(path.join(f.root,'.agents/orchestration/runtime',f.id+'.json'),JSON.stringify(f.state));
  assert.equal((await f.arm()).isError,true);
  assert.equal(f.phases.length,0);
  assert.equal(fs.existsSync(path.join(f.root,k.native_guard)),false);
  k.dispatch_claim = {ref:'core-claim'};
  assert.match(f.call().reason,/no core takeover/);
  delete k.dispatch_claim;
  f.state.execution.advisor_reconciliation.approval_ref = 'native-approved';
  assert.equal(f.call().block,true);
});

test('default v6 core does not opt into native or advisor', t => {
  const f = fixture(t);
  f.state.workflow_definition_version = 6;
  const k = f.state.execution.project_knowledge;
  k.mode = 'knowledge-v2';
  k.adoption_ref = 'workflow-definition:6/default-knowledge-v2';
  delete k.native_guard;
  delete f.state.execution.advisor_reconciliation;
  assert.equal(f.call(),undefined);
  assert.deepEqual(f.phases,[]);
});

test('armed native intent cannot be substituted or lose its binding silently', async t => {
  const f=fixture(t);
  assert.equal((await f.arm()).isError,undefined);
  assert.equal((await f.arm()).isError,true);
  f.state.execution.project_knowledge.intent.sha256='b'.repeat(64);
  assert.equal(f.call().block,true);
  assert.equal(f.journal().entries.length,0);
  f.state.execution.project_knowledge.intent.sha256='a'.repeat(64);
  fs.unlinkSync(path.join(f.root,'.agents/orchestration/runtime',f.id+'-evidence/advisor-concerns.json'));
  assert.equal(f.call().block,true,'missing ledger must retain armed native obligation');
});

test('conflicted inventory and held journal lock retain original lifecycle evidence', async t => {
  const f=fixture(t);
  await f.arm();
  assert.equal(f.call(),undefined);
  const started=f.lifecycle('started');
  assert.equal(f.corroborate(started).status,'registered');
  f.guard.lifecycle(started);
  assert.equal(f.journal().entries[0].status,'started');
  const terminal=f.lifecycle('completed');
  f.corroborate(terminal);
  const ledger=loadLedger(f.root,f.id);
  ledger.inventory.native_gaps.push('native_terminal_status_conflict:'+f.journal().entries[0].native_id);
  saveLedger(f.root,ledger);
  f.guard.lifecycle(terminal);
  assert.equal(f.journal().entries[0].status,'started');
  const repaired=loadLedger(f.root,f.id);
  repaired.inventory.native_gaps=[];
  saveLedger(f.root,repaired);
  const lock=path.join(f.root,f.rel+'.lock');
  fs.writeFileSync(lock,'retained lock');
  f.guard.lifecycle(terminal);
  assert.equal(f.journal().entries[0].status,'started');
  assert.equal(fs.readFileSync(lock,'utf8'),'retained lock');
  fs.unlinkSync(lock);
  f.guard.lifecycle(terminal);
  assert.equal(f.journal().entries[0].status,'completed');
});

test('stale journal writer refuses without overwriting intervening bytes', async t => {
  let concurrent;
  const f=fixture(t,(root,rel)=>{
    const file=path.join(root,rel);
    const value=JSON.parse(fs.readFileSync(file,'utf8'));
    // Simulate another cooperating writer changing the journal during preflight.
    concurrent=JSON.stringify(value,null,2)+'\n';
    fs.writeFileSync(file,concurrent);
  });
  assert.equal((await f.arm()).isError,undefined);
  const verdict=f.call();
  assert.equal(verdict.block,true);
  assert.match(verdict.reason,/stale native journal/);
  assert.equal(fs.readFileSync(path.join(f.root,f.rel),'utf8'),concurrent);
  assert.equal(f.journal().entries.length,0);
});

test('outstanding native dispatch retains known binding obligation', async t => {
  const f=fixture(t);
  assert.equal((await f.arm()).isError,undefined);
  assert.equal(f.call(),undefined);
  assert.equal(f.journal().entries[0].status,'expected');
  assert.equal(f.call().block,true,'outstanding dispatch cannot be reused or silently launched again');
  const started=f.lifecycle('started');
  assert.equal(f.corroborate(started).status,'registered');
  f.guard.lifecycle(started);
  assert.equal(f.journal().entries[0].status,'started');
  assert.equal(f.call().block,true,'started dispatch still blocks another launch');
  const terminal=f.lifecycle('completed');
  assert.equal(f.corroborate(terminal).status,'registered');
  f.guard.lifecycle(terminal);
  assert.equal(f.journal().entries[0].status,'completed');
  assert.equal(f.call().block,true,'a fresh dispatch still requires an exact arm');
});
