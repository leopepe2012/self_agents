import assert from 'node:assert/strict';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { spawnSync } from 'node:child_process';
import { test } from 'node:test';
import advisorReconciliationGate from '../../.omp/extensions/advisor-reconciliation-gate.mjs';
import {
  loadLedger, newLedger, registerInventory, saveLedger, findBoundLedger
} from '../scripts/advisor-reconciliation-core.mjs';
import { run } from '../scripts/advisor-reconcile.mjs';

function fixture(t, { mode = 'checkpoint', advisor = true, git = true, workflowId = 'STAGE_3' } = {}) {
  const root = fs.mkdtempSync(path.join(os.tmpdir(), 'ar-stage3-'));
  t.after(() => fs.rmSync(root, { recursive: true, force: true }));
  const sessions = path.join(root, 'sessions');
  const mainFile = path.join(sessions, 'main.jsonl');
  const advisorDir = path.join(sessions, 'main');
  fs.mkdirSync(advisorDir, { recursive: true });
  fs.writeFileSync(mainFile, '{"type":"session"}\n');
  if (advisor) fs.writeFileSync(path.join(advisorDir, '__advisor.jsonl'), '{"type":"session"}\n');
  // F2: reviewer is a real, materialized child session in a separate artifact.
  // A synthetic completed event with no actual source must no longer look clean.
  fs.writeFileSync(path.join(sessions, 'reviewer-1.jsonl'), '{"type":"session"}\n');
  fs.mkdirSync(path.join(sessions, 'reviewer-1'), { recursive: true });
  fs.writeFileSync(path.join(sessions, 'reviewer-1', '__advisor.jsonl'), '{"type":"session"}\n');
  const runtimeDir = path.join(root, '.agents', 'orchestration', 'runtime');
  const evidenceDir = path.join(runtimeDir, `${workflowId}-evidence`);
  fs.mkdirSync(evidenceDir, { recursive: true });
  const reportRef = `.agents/orchestration/runtime/${workflowId}-evidence/review.json`;
  const reportFile = path.join(root, reportRef);
  const runtime = {
    workflow_id: workflowId, workflow_name: 'wf_quick_update', status: 'running',
    current_state: 'CODE_REVIEW', execution: { review_cycle: 0,
      advisor_reconciliation: { mode,
        ledger_ref: `.agents/orchestration/runtime/${workflowId}-evidence/advisor-concerns.json` }
    }, artifacts: { review_report: reportRef }, approval: { status: 'approved' },
    testing: { cycle: 1 }, metadata: { raw_context: { agent_outputs: [] } }
  };
  const runtimeFile = path.join(runtimeDir, `${workflowId}.json`);
  const saveRuntime = () => fs.writeFileSync(runtimeFile, JSON.stringify(runtime));
  saveRuntime();
  const handles = new Map(); const bus = new Map();
  const setupHook = () => {
    const h = new Map(), b = new Map();
    advisorReconciliationGate({on:(name, callback) => h.set(name, callback),
      events:{on:(name, callback) => b.set(name, callback)}});
    return { handles:h, bus:b };
  };
  advisorReconciliationGate({on:(name, callback)=>handles.set(name, callback),
    events:{on:(name, callback)=>bus.set(name, callback)}});
  const ctx = { cwd: root, agent: {kind:'main'},
    sessionManager:{getSessionFile:()=>mainFile} };
  const writeEvent = (overrides={}) => handles.get('tool_result')({
    toolName:'write', isError:false, input:{path:runtimeFile}, ...overrides
  },ctx);
  const taskEvent = (input, id = 'task-1', context=ctx) => handles.get('tool_call')({
    toolName:'task', toolCallId:id, input
  },context);
  const reviewer = (id='task-1') => taskEvent({context:'review',tasks:[{agent:'code_reviewer',task:'review'}]},id);
  const lifecycle = (overrides={}) => bus.get('task:subagent:lifecycle')({
    status:'completed', agent:'code_reviewer', id:'reviewer-1', index:0,
    parentToolCallId:'task-1', sessionFile:path.join(sessions,'reviewer-1.jsonl'),
    ...overrides
  });
  const finishReview = () => {
    fs.writeFileSync(reportFile,'{"accepted":true}\n');
    runtime.execution.review_cycle=1;
    saveRuntime();
    return run(['reconcile','--root',root,'--workflow-id',workflowId]);
  };
  if(git) {
    const cmd = args => spawnSync('git', args, {cwd:root,encoding:'utf8'});
    assert.equal(cmd(['init','-q']).status,0);
    assert.equal(cmd(['-c','user.name=Test','-c','user.email=stage3@example.invalid',
      'commit','--allow-empty','-qm','init']).status,0);
  }
  return {root,sessions,mainFile,advisorDir,ctx,writeEvent,reviewer,taskEvent,lifecycle,finishReview,
    handles,bus,setupHook,workflowId,runtime,runtimeFile,reportFile,saveRuntime,
    evidenceDir,ledgerFile:path.join(evidenceDir,'advisor-concerns.json')};
}

function nativeReview(f) {
  f.writeEvent();
  assert.equal(f.reviewer(),undefined);
  f.lifecycle();
  assert.equal(loadLedger(f.root,f.workflowId).pending_review.state,'pending');
}

test('VP-008 missing session preserves startup and blocks protected operations', async t => {
  const f = fixture(t);
  f.runtime.workflow_definition_version = 6;
  f.saveRuntime();
  fs.unlinkSync(f.mainFile);
  const call = (toolName, input) => f.handles.get('tool_call')({toolName, input, toolCallId:'startup'}, f.ctx);
  const before = fs.readdirSync(f.evidenceDir).sort();
  for (const tool of ['read', 'grep', 'glob', 'find', 'ls']) {
    await t.test(`${tool} remains usable`, () => assert.equal(call(tool, {path:'notes.txt'}), undefined));
  }
  await t.test('ordinary bash remains usable', () => assert.equal(call('bash', {command:'git status'}), undefined));
  await t.test('unmarked thinker remains usable', () => assert.equal(call('task', {agent:'thinker', task:'analysis'}), undefined));
  await t.test('marked task is refused', () => {
    const verdict = call('task', {agent:'implementer', task:'KNOWLEDGE_CORE_BOUNDARY d1 ' + 'a'.repeat(64)});
    assert.equal(verdict?.block, true);
    assert.match(verdict.reason, /session file unavailable/);
  });
  for (const [tool, input] of [
    ['bash', {command:'python .agents/scripts/knowledge_operator_recovery.py recover'}],
    ['python', {code:'knowledge_operator_recovery recover'}],
    ['bash', {script:'knowledge_operator_recovery', args:['recover']}],
  ]) {
    await t.test(`${tool} operator recovery is refused`, () => assert.equal(call(tool, input)?.block, true));
  }
  assert.deepEqual(fs.readdirSync(f.evidenceDir).sort(), before);
});

test('successful native runtime write binds one checkpoint workflow and main session',t=>{
  const f=fixture(t);
  f.writeEvent();
  const ledger=loadLedger(f.root,f.workflowId);
  assert.equal(ledger.inventory.sessions.length,1);
  assert.equal(ledger.inventory.sessions[0].advisor_state,'enabled');
  assert.equal(findBoundLedger(f.root,f.mainFile)?.workflow_id,f.workflowId);
  const bytes=fs.readFileSync(f.ledgerFile);
  f.writeEvent();
  assert.deepEqual(fs.readFileSync(f.ledgerFile),bytes,'repeat write may not replace an existing binding');
  assert.equal(ledger.pending_review,undefined);
});

test('no advisor transcript does not manufacture disabled/settled advisor coverage',t=>{
  const f=fixture(t,{advisor:false});
  f.writeEvent();
  assert.equal(loadLedger(f.root,f.workflowId).inventory.sessions[0].advisor_state,'unknown');
});

test('failed/unrelated write and child task do not bind workflow',t=>{
  const f=fixture(t);
  f.writeEvent({isError:true});
  f.writeEvent({toolName:'bash'});
  f.writeEvent({input:{path:path.join(f.root,'notes.json')}});
  assert.equal(fs.existsSync(f.ledgerFile),false);
  assert.equal(f.taskEvent({agent:'code_reviewer' },'task-child',{
    ...f.ctx,agent:{kind:'sub'}}),undefined);
});

test('DIRECT session without workflow state never gets a checkpoint obligation',async t=>{
  const f=fixture(t);
  fs.unlinkSync(f.runtimeFile);
  assert.equal(f.taskEvent({agent:'implementer'},'unrelated'),undefined);
  assert.equal(await f.handles.get('session_stop')({},f.ctx),undefined);
  assert.equal(fs.existsSync(f.ledgerFile),false);
});

test('pending successful reviewer does not veto otherwise allowed dispatch or replace its evidence',t=>{
  const f=fixture(t);nativeReview(f);
  assert.equal(f.taskEvent({agent:'implementer'},'implement-before-reconcile'),undefined);
  assert.equal(f.taskEvent({context:'mixed',tasks:[{agent:'code_reviewer'},{agent:'tester'}]},'mixed'),undefined);
  assert.equal(f.reviewer('second-reviewer'),undefined);
  assert.equal(loadLedger(f.root,f.workflowId).pending_review.state,'pending');
});

test('accepted reviewer reconciles once; non-review dispatch after clean receipt is allowed',t=>{
  const f=fixture(t);nativeReview(f);
  assert.equal(f.finishReview().status,'reconciled');
  assert.equal(f.taskEvent({agent:'tester'},'task-after-review'),undefined);
  const before=fs.readFileSync(f.ledgerFile);
  assert.equal(run(['reconcile','--root',f.root,'--workflow-id',f.workflowId]).status,'already_reconciled');
  assert.deepEqual(fs.readFileSync(f.ledgerFile),before);
});

test('material unresolved concern does not veto dispatch or established remediation route',t=>{
  const f=fixture(t);
  // Insert a known advisor note before one-shot review reconciliation.
  fs.appendFileSync(path.join(f.advisorDir,'__advisor.jsonl'),JSON.stringify({
    type:'message',id:'concern-1',message:{role:'assistant',content:[{
      type:'toolCall',id:'call-1',name:'advise',arguments:{severity:'concern',
        note:'**Target:** service.method\n**Issue:** retries duplicate writes\n**Evidence:** observed retry\n**Impact:** duplicate charges\n**Action:** review idempotency'}
    }]}
  })+'\n');
  nativeReview(f); f.finishReview();
  const ledger=loadLedger(f.root,f.workflowId);
  assert.equal(ledger.concerns.length,1);
  assert.equal(f.taskEvent({agent:'implementer'},'early-implement'),undefined);
  f.runtime.current_state='REMEDIATION';f.saveRuntime();
  assert.equal(f.taskEvent({agent:'implementer'},'remediation-implement'),undefined,
    'existing workflow remediation guards retain mutation/approval authority');
});

test('failed reviewer may be redispatched in the same active review state',t=>{
  const f=fixture(t);f.writeEvent();f.reviewer();f.lifecycle({status:'failed'});
  assert.equal(loadLedger(f.root,f.workflowId).pending_review.state,'failed');
  assert.equal(f.reviewer('retry'),undefined);
  f.lifecycle({status:'completed',parentToolCallId:'retry',id:'reviewer-2'});
  assert.equal(loadLedger(f.root,f.workflowId).pending_review.state,'pending');
});

test('report replaced after reconciliation does not veto dispatch or rewrite evidence',t=>{
  const f=fixture(t);nativeReview(f);f.finishReview();
  fs.writeFileSync(f.reportFile,'{"accepted":false}\n');
  const original=fs.readFileSync(f.ledgerFile);
  assert.equal(f.taskEvent({agent:'tester'},'stale'),undefined);
  assert.deepEqual(fs.readFileSync(f.ledgerFile),original);
});

test('completion assessment requests a decision for an unresolved review receipt',t=>{
  const f=fixture(t);nativeReview(f);
  const before=fs.readFileSync(f.ledgerFile);
  let assessment, diagnostic;
  try {
    assessment=run(['completion-assessment','--root',f.root,'--workflow-id',f.workflowId]);
  } catch (error) {
    diagnostic=error.message;
  }
  assert.ok(assessment, `completion-assessment must be available: ${diagnostic}`);
  assert.equal(assessment.decision_required,true);
  assert.deepEqual(fs.readFileSync(f.ledgerFile),before);
});

test('terminal checkpoint stop is read-only and does not veto a missing receipt',async t=>{
  const f=fixture(t);nativeReview(f);
  f.runtime.current_state='COMPLETED';f.runtime.status='completed';f.saveRuntime();
  const ledgerBefore=fs.readFileSync(f.ledgerFile);
  assert.equal(await f.handles.get('session_stop')({},f.ctx),undefined);
  assert.deepEqual(fs.readFileSync(f.ledgerFile),ledgerBefore);
  // Restore the review state to generate the normal accepted receipt.
  f.runtime.current_state='CODE_REVIEW';f.runtime.status='running';f.saveRuntime();
  f.finishReview();
  f.runtime.current_state='COMPLETED';f.runtime.status='completed';f.saveRuntime();
  const verified=fs.readFileSync(f.ledgerFile);
  assert.equal(await f.handles.get('session_stop')({},f.ctx),undefined);
  assert.deepEqual(fs.readFileSync(f.ledgerFile),verified);
});

test('review obligation survives extension re-initialization without vetoing dispatch',t=>{
  const f=fixture(t);nativeReview(f);
  const fresh=f.setupHook();
  assert.equal(fresh.handles.get('tool_call')({toolName:'task',toolCallId:'new-dispatch',
    input:{agent:'tester'}},f.ctx),undefined);
  assert.equal(loadLedger(f.root,f.workflowId).pending_review.state,'pending');
});

test('one main session cannot silently bind to two checkpoint workflows',t=>{
  const f=fixture(t);f.writeEvent();
  const another='OTHER_WF';
  const newFile=path.join(f.root,'.agents','orchestration','runtime',`${another}.json`);
  const cloned={...f.runtime,workflow_id:another,execution:{...f.runtime.execution,
    advisor_reconciliation:{mode:'checkpoint',ledger_ref:
      `.agents/orchestration/runtime/${another}-evidence/advisor-concerns.json`}}};
  fs.writeFileSync(newFile,JSON.stringify(cloned));
  const warnings=[];const previous=console.warn;console.warn=s=>warnings.push(String(s));
  try { f.writeEvent({input:{path:newFile}}); }
  finally { console.warn=previous; }
  assert.match(warnings.join(' '),/session_bound_to_other_workflow/);
  assert.equal(fs.existsSync(path.join(f.root,'.agents','orchestration','runtime',
    `${another}-evidence`,'advisor-concerns.json')),false);
});
