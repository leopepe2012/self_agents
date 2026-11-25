import assert from 'node:assert/strict';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { test } from 'node:test';
import { createKnowledgeGuard } from '../scripts/knowledge-native-guard.mjs';
import { newLedger, registerInventory, saveLedger } from '../scripts/advisor-reconciliation-core.mjs';

function fixture(t) {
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
    if (phase === 'preflight') return {outcome:'ready',boundary_baseline:{contract:'knowledge-baseline/v2',head:'a'.repeat(40),entries:{}}};
    return {outcome:'verified',findings:[]};
  });
  const arm = () => tool.execute('tool',{workflow_id:id,dispatch_id:'d1',role:'implementer'},null,null,ctx);
  const call = (items=[{agent:'implementer',task:'Implement'}]) =>
    guard.before({toolCallId:'tool-1',input:{tasks:items}},ctx,ledger,state);
  const journal = () => JSON.parse(fs.readFileSync(path.join(root,rel),'utf8'));
  return {guard,root,id,state,ledger,ctx,arm,call,journal,phases};
}

test('native serialized boundary requires arm, captures before dispatch, records terminal lifecycle', async t=>{
  const f=fixture(t);
  assert.equal(f.call().block,true);
  assert.equal((await f.arm()).isError,undefined);
  assert.equal(f.call([{agent:'implementer',task:'one'},{agent:'tester',task:'two'}]).block,true);
  assert.equal(f.call(),undefined);
  assert.deepEqual(f.phases,['verify','preflight']);
  const entry=f.journal().entries[0];
  assert.equal(entry.status,'expected');
  assert.equal(entry.dispatch_id,'d1');
  assert.match(entry.native_id,/^native_[0-9a-f]{32}$/);
  assert.ok(fs.existsSync(path.join(f.root,entry.baseline.ref)));
  f.guard.lifecycle({parentToolCallId:'tool-1',index:0,agent:'implementer',id:'child-1',status:'completed'});
  assert.equal(f.journal().entries[0].status,'completed');
  assert.equal(f.call().block,true);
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
