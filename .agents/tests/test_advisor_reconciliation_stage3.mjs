import assert from 'node:assert/strict';
import { createHash } from 'node:crypto';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { spawnSync } from 'node:child_process';
import { test } from 'node:test';
import advisorReconciliationGate from '../../.omp/extensions/advisor-reconciliation-gate.mjs';
import {
  loadWorkflowRuntime, loadLedger, newLedger, registerInventory, saveLedger
} from '../scripts/advisor-reconciliation-core.mjs';
import { run } from '../scripts/advisor-reconcile.mjs';
import { dispatchCheckpointVerdict } from '../scripts/advisor-reconciliation-enforcement.mjs';
import { workflowInventory } from '../scripts/advisor-session.mjs';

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
  const ledgerFile = path.join(evidenceDir, 'advisor-concerns.json');
  saveLedger(root, newLedger(workflowId));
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
  return {root,sessions,mainFile,advisorDir,ctx,reviewer,taskEvent,lifecycle,finishReview,
    handles,bus,setupHook,workflowId,runtime,runtimeFile,reportFile,saveRuntime,
    evidenceDir,ledgerFile};
}

function zodStub() {
  const make = () => {
    const node = {};
    for (const name of ['string', 'number', 'boolean', 'array', 'record', 'any', 'unknown',
      'literal', 'enum', 'nativeEnum', 'bigint', 'date', 'null', 'undefined']) {
      node[name] = () => make();
    }
    node.object = shape => ({ shape, ...make() });
    node.union = options => ({ options, ...make() });
    node.intersection = options => ({ options, ...make() });
    for (const name of ['regex', 'min', 'max', 'int', 'nonempty', 'optional', 'nullable',
      'default', 'describe', 'refine', 'transform']) {
      node[name] = () => make();
    }
    return node;
  };
  return make();
}

function nativeReview(f) {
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
    assert.match(verdict.reason, /fresh matching claim|role required|session file unavailable/);
  });
  for (const [tool, input] of [
    ['bash', {command:'python .agents/scripts/knowledge_operator_recovery.py recover'}],
    ['python', {code:'knowledge_operator_recovery recover'}],
    ['bash', {script:'knowledge_operator_recovery', args:['recover']}],
  ]) {
    await t.test(`${tool} recovery is not granted by absent session`, () => {
      const verdict = call(tool, input);
      assert.equal(verdict?.block, undefined, 'sessionless hook does not infer session authority for CLI tools');
    });
  }
  assert.deepEqual(fs.readdirSync(f.evidenceDir).sort(), before);
});

test('successful native review dispatch records one workflow obligation without main session binding',t=>{
  const f=fixture(t);
  const ledger=loadLedger(f.root,f.workflowId);
  assert.equal(ledger.mode,'checkpoint','the only advisor ledger mode is checkpoint');
  assert.equal(ledger.inventory.sessions.length,0);
  assert.equal(loadWorkflowRuntime(f.root,f.workflowId)?.workflow_id,f.workflowId);
  nativeReview(f);
  const bytes=fs.readFileSync(f.ledgerFile);
  f.lifecycle();
  assert.deepEqual(fs.readFileSync(f.ledgerFile),bytes,'duplicate lifecycle callback must not rewrite the ledger');
  assert.equal(loadLedger(f.root,f.workflowId).pending_review.state,'pending');
});

test('successful native review dispatch needs no pilot arm: the gate registers no knowledge_dispatch_arm tool',t=>{
  const registered=[];
  advisorReconciliationGate({zod:zodStub(),registerTool:tool=>registered.push(tool.name),
    on:()=>{},events:{on:()=>{}}});
  assert.ok(registered.includes('inspect'),`host tools remain registered: ${registered.join(',')}`);
  assert.equal(registered.includes('knowledge_dispatch_arm'),false,
    'native pilot arming is deleted; checkpoint review dispatch needs no arm');
});

test('no advisor transcript does not manufacture disabled/settled advisor coverage',t=>{
  const f=fixture(t,{advisor:false});
  const inventory=workflowInventory(f.root,f.workflowId);
  assert.deepEqual(inventory.records,[]);
  assert.deepEqual(inventory.diagnostics,[]);
  assert.equal(loadLedger(f.root,f.workflowId).pending_review,undefined);
});

test('failed/unrelated write and child task do not bind workflow',t=>{
  const f=fixture(t);
  const before=fs.readFileSync(f.ledgerFile);
  assert.equal(f.taskEvent({agent:'thinker',task:'analysis'},'unrelated-task'),undefined);
  assert.deepEqual(fs.readFileSync(f.ledgerFile),before);
  assert.equal(f.taskEvent({agent:'code_reviewer' },'task-child',{
    ...f.ctx,agent:{kind:'sub'}}),undefined);
  assert.deepEqual(fs.readFileSync(f.ledgerFile),before);
});

test('DIRECT session without workflow state never gets a checkpoint obligation',async t=>{
  const f=fixture(t);
  fs.unlinkSync(f.runtimeFile);
  fs.unlinkSync(f.ledgerFile);
  assert.equal(f.taskEvent({agent:'thinker',task:'unrelated'},'unrelated'),undefined);
  assert.equal(await f.handles.get('session_stop')({},f.ctx),undefined);
  assert.equal(fs.existsSync(f.ledgerFile),false);
});

test('pending successful reviewer does not veto otherwise allowed dispatch or replace its evidence',t=>{
  const f=fixture(t);nativeReview(f);
  assert.equal(f.taskEvent({agent:'thinker',task:'analyze'},'implement-before-reconcile'),undefined);
  assert.equal(f.taskEvent({context:'mixed',tasks:[{agent:'code_reviewer',task:'review'},{agent:'thinker',task:'analyze'}]},'mixed'),undefined);
  assert.equal(f.reviewer('second-reviewer'),undefined);
  assert.equal(loadLedger(f.root,f.workflowId).pending_review.state,'pending');
});

test('accepted reviewer reconciles once; non-review dispatch after clean receipt is allowed',t=>{
  const f=fixture(t);nativeReview(f);
  assert.equal(f.finishReview().status,'reconciled');
  assert.equal(f.taskEvent({agent:'thinker',task:'analyze'},'task-after-review'),undefined);
  const before=fs.readFileSync(f.ledgerFile);
  assert.equal(run(['reconcile','--root',f.root,'--workflow-id',f.workflowId]).status,'already_reconciled');
  assert.deepEqual(fs.readFileSync(f.ledgerFile),before);
});

test('pre-o-018: advisor binds the host-retained review input by its exact ref and digest',t=>{
  const f=fixture(t);nativeReview(f);
  // Produce ref and bytes through the host's own put-evidence publication, never by hand.
  fs.writeFileSync(path.join(f.root,'.gitignore'),'.agents/orchestration/runtime/\n');
  fs.writeFileSync(path.join(f.root,'.agents/orchestration/runtime',`${f.workflowId}.json`),JSON.stringify({
    workflow_id:f.workflowId,workflow_name:'wf_bug_resolving',workflow_definition_version:6,current_state:'CODE_REVIEW',
    execution:{project_knowledge:{mode:'knowledge-v2',adoption_ref:'workflow-definition:6/default-knowledge-v2'}}}));
  const host=spawnSync(process.env.PYTHON || 'python', ['-c',
    'import json,sys; from pathlib import Path; import knowledge_operations as o, knowledge_process as p;'+
    'root=Path(sys.argv[1]).resolve(); w=sys.argv[2];'+
    'cap="a"*64; env={"capability":cap,"root":str(root),"actor":{"kind":"main"},"method":"put-evidence",'+
    '"params":{"workflow_id":w,"name_hint":"review-report","content":{"review_findings":[]}}};'+
    'r=o._serve_request(root,p.host_identity(__import__("os").getppid()),cap.encode(),json.dumps(env).encode());'+
    'print(json.dumps(r["result"]))', f.root, f.workflowId],
    { cwd: path.resolve('.'), encoding: 'utf8', env: { ...process.env, PYTHONPATH: path.resolve('.agents/scripts') } });
  assert.equal(host.status, 0, host.stderr);
  const hosted = JSON.parse(host.stdout);
  const bytes = fs.readFileSync(path.join(f.root, hosted.ref));
  assert.equal(hosted.ref, `.agents/orchestration/runtime/${f.workflowId}-evidence/core-input-review-report-${hosted.sha256}.json`);
  assert.equal(createHash('sha256').update(bytes).digest('hex'), hosted.sha256);
  assert.deepEqual(JSON.parse(bytes.toString('utf8')), { review_findings: [] });
  const sha = hosted.sha256, ref = hosted.ref;
  f.runtime.artifacts.review_report=ref;
  f.runtime.execution.review_cycle=1;f.saveRuntime();
  assert.equal(run(['reconcile','--root',f.root,'--workflow-id',f.workflowId]).status,'reconciled');
  const ledger=fs.readFileSync(f.ledgerFile,'utf8');
  assert.ok(ledger.includes(ref),'the receipt names the retained input');
  assert.ok(ledger.includes(sha),'the receipt pins its digest');
});

test('pre-o-019: replacing the retained review bytes fails the advisor checkpoint',t=>{
  const f=fixture(t);nativeReview(f);
  const content='{"review_findings":[]}';
  const sha=createHash('sha256').update(content).digest('hex');
  const ref=`.agents/orchestration/runtime/${f.workflowId}-evidence/core-input-review-report-${sha}.json`;
  fs.writeFileSync(path.join(f.root,ref),content);
  f.runtime.artifacts.review_report=ref;
  f.runtime.execution.review_cycle=1;f.saveRuntime();
  run(['reconcile','--root',f.root,'--workflow-id',f.workflowId]);
  const problems=()=>dispatchCheckpointVerdict(f.root,loadLedger(f.root,f.workflowId),f.runtime).problems;
  assert.deepEqual(problems(),[]);
  fs.writeFileSync(path.join(f.root,ref),'{"review_findings":["replaced"]}');
  assert.ok(problems().includes('review_report_stale'),problems().join(','));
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
  const initial=loadLedger(f.root,f.workflowId);
  registerInventory(initial,{sessions_root:f.sessions,expected_dispatch_ids:[],
    sessions:[{session_id:'main1',kind:'main',role:'main',session_file:'main.jsonl',advisor_state:'enabled'}]});
  saveLedger(f.root,initial);
  nativeReview(f); f.finishReview();
  const ledger=loadLedger(f.root,f.workflowId);
  assert.equal(ledger.concerns.length,1);
  assert.equal(f.taskEvent({agent:'thinker',task:'analyze'},'early-implement'),undefined);
  f.runtime.current_state='REMEDIATION';f.saveRuntime();
  assert.equal(f.taskEvent({agent:'thinker',task:'analyze'},'remediation-implement'),undefined,
    'advisor obligation does not veto otherwise admissible non-writer dispatch');
});

test('failed reviewer may be redispatched in the same active review state',t=>{
  const f=fixture(t);f.reviewer();f.lifecycle({status:'failed'});
  assert.equal(loadLedger(f.root,f.workflowId).pending_review.state,'failed');
  assert.equal(f.reviewer('retry'),undefined);
  f.lifecycle({status:'completed',parentToolCallId:'retry',id:'reviewer-2'});
  assert.equal(loadLedger(f.root,f.workflowId).pending_review.state,'pending');
});

test('report replaced after reconciliation does not veto dispatch or rewrite evidence',t=>{
  const f=fixture(t);nativeReview(f);f.finishReview();
  fs.writeFileSync(f.reportFile,'{"accepted":false}\n');
  const original=fs.readFileSync(f.ledgerFile);
  assert.equal(f.taskEvent({agent:'thinker',task:'analyze'},'stale'),undefined);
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
    input:{tasks:[{agent:'thinker',task:'analysis'}]}},f.ctx),undefined);
  assert.equal(loadLedger(f.root,f.workflowId).pending_review.state,'pending');
});

test('one main session cannot silently bind to two checkpoint workflows',t=>{
  const f=fixture(t);
  const before=fs.readFileSync(f.ledgerFile);
  const another='OTHER_WF';
  const runtimeDir=path.join(f.root,'.agents','orchestration','runtime');
  const otherLedger=path.join(runtimeDir,`${another}-evidence`,'advisor-concerns.json');
  fs.mkdirSync(path.dirname(otherLedger),{recursive:true});
  const newFile=path.join(runtimeDir,`${another}.json`);
  const cloned={...f.runtime,workflow_id:another,execution:{...f.runtime.execution,
    advisor_reconciliation:{mode:'checkpoint',ledger_ref:
      `.agents/orchestration/runtime/${another}-evidence/advisor-concerns.json`}}};
  fs.writeFileSync(newFile,JSON.stringify(cloned));
  saveLedger(f.root,newLedger(another));
  const otherBefore=fs.readFileSync(otherLedger);
  const warnings=[];const previous=console.warn;console.warn=s=>warnings.push(String(s));
  let result;
  try {
    result=f.taskEvent({context:'review',tasks:[{agent:'code_reviewer',task:'review'}]},'ambiguous-review');
  } finally { console.warn=previous; }
  assert.equal(result,undefined);
  assert.match(warnings.join(' '),/ambiguous_review_workflow/);
  const inventory=workflowInventory(f.root,null);
  assert.ok(inventory.records.some(record=>record.reason==='ambiguous_review_workflow' &&
    record.workflow_id===undefined));
  assert.deepEqual(fs.readFileSync(f.ledgerFile),before,
    'ambiguous review must not mutate the first workflow ledger');
  assert.deepEqual(fs.readFileSync(otherLedger),otherBefore,
    'ambiguous review must not mutate the second workflow ledger');
});
