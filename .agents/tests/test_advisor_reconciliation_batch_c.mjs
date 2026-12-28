import assert from 'node:assert/strict';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { spawnSync } from 'node:child_process';
import { test } from 'node:test';
import * as advisorCore from '../scripts/advisor-reconciliation-core.mjs';
import * as advisorEnforcement from '../scripts/advisor-reconciliation-enforcement.mjs';
import * as advisorSession from '../scripts/advisor-session.mjs';
const requireExport = (module, name) => (...args) => {
  if (typeof module[name] !== 'function') throw new Error(`${name} unavailable`);
  return module[name](...args);
};
const newLedger = requireExport(advisorCore, 'newLedger');
const registerInventory = requireExport(advisorCore, 'registerInventory');
const collect = requireExport(advisorCore, 'collect');
const markAcceptedReview = requireExport(advisorCore, 'markAcceptedReview');
const saveLedger = requireExport(advisorCore, 'saveLedger');
const loadLedger = requireExport(advisorCore, 'loadLedger');
const recordNativeDispatches = requireExport(advisorCore, 'recordNativeDispatches');
const recordReviewerLifecycle = requireExport(advisorCore, 'recordReviewerLifecycle');
const recordNativeChildLifecycle = requireExport(advisorCore, 'recordNativeChildLifecycle');
const transcriptDriftIssues = requireExport(advisorEnforcement, 'transcriptDriftIssues');
const checkpointVerdict = requireExport(advisorEnforcement, 'checkpointVerdict');
const workspaceFingerprint = requireExport(advisorEnforcement, 'workspaceFingerprint');
const completionAssessment = requireExport(advisorEnforcement, 'completionAssessment');
const approvedCompletionItems = requireExport(advisorEnforcement, 'approvedCompletionItems');
const recordWarning = requireExport(advisorSession, 'recordWarning');
const workflowInventory = requireExport(advisorSession, 'workflowInventory');
import crypto from 'node:crypto';
import advisorReconciliationGate from '../../.omp/extensions/advisor-reconciliation-gate.mjs';
import { run } from '../scripts/advisor-reconcile.mjs';

function fixture(t, { enrolled = true } = {}) {
  const root=fs.mkdtempSync(path.join(os.tmpdir(),'ar-c-'));
  t.after(()=>fs.rmSync(root,{recursive:true,force:true}));
  const sessionRoot=path.join(root,'sessions');
  const dir=path.join(root,'.agents','orchestration','runtime');
  const workflowId='BATCH_C';
  fs.mkdirSync(path.join(sessionRoot,'main'),{recursive:true});
  fs.mkdirSync(path.join(dir,`${workflowId}-evidence`),{recursive:true});
  const mainSession=path.join(sessionRoot,'main.jsonl');
  const advice=path.join(sessionRoot,'main','__advisor.engineeringguard.jsonl');
  fs.writeFileSync(mainSession,'{}\n');
  fs.writeFileSync(advice,'{"type":"session"}\n');
  const ledger=newLedger(workflowId);
  registerInventory(ledger,{sessions_root:sessionRoot,expected_dispatch_ids:[],sessions:[{session_id:'main1',kind:'main',role:'main',session_file:'main.jsonl',advisor_state:'enabled'}]});
  collect(ledger);
  const reviewRef=`.agents/orchestration/runtime/${workflowId}-evidence/review.json`;
  fs.writeFileSync(path.join(root,reviewRef),'ok\n');
  const runtime={workflow_id:workflowId,workflow_name:'wf_quick_update',status:'running',current_state:'CODE_REVIEW',artifacts:{review_report:reviewRef},approval:{status:'approved'},testing:{cycle:1},execution:{review_cycle:1,...(enrolled?{advisor_reconciliation:{mode:'checkpoint',ledger_ref:`.agents/orchestration/runtime/${workflowId}-evidence/advisor-concerns.json`}}:{})}};
  const runtimePath=path.join(dir,`${workflowId}.json`);
  fs.writeFileSync(runtimePath,JSON.stringify(runtime));
  markAcceptedReview(root,ledger,runtime);
  saveLedger(root,ledger);
  return {root,sessionRoot,mainSession,advice,dir,ledger,workflowId,runtime,runtimePath};
}
const call=(args,cwd)=>spawnSync('git',args,{cwd,encoding:'utf8'});

test('unenrolled and checkpoint assessments surface real warnings; only checkpoint carries obligations', t => {
  const f=fixture(t);
  for (const mode of [null, 'checkpoint']) {
    if (mode) f.runtime.execution.advisor_reconciliation={mode};
    else delete f.runtime.execution.advisor_reconciliation;
    fs.writeFileSync(f.runtimePath,JSON.stringify(f.runtime));
    const assessment=completionAssessment(f.root,f.workflowId);
    if (mode==='checkpoint') {
      assert.notEqual(assessment.raw_verdict.status,'not_enrolled');
      assert.ok(assessment.items.length>0);
    } else {
      assert.equal(assessment.raw_verdict.status,'not_enrolled');
      assert.deepEqual(assessment.items,[]);
      assert.equal(assessment.decision_required,false);
    }
  }
  f.runtime.execution.advisor_reconciliation={mode:'checkpoint'};
  fs.writeFileSync(f.runtimePath,JSON.stringify(f.runtime));
  const warning=recordWarning(f.root,{workflow_id:f.workflowId,category:'D1',
    reason:'actual_diagnostic',correlation:{call_id:'checkpoint-warning'}});
  const assessment=completionAssessment(f.root,f.workflowId);
  assert.ok(assessment.items.some(item=>item.id===warning.occurrence_id && item.kind==='warning'));
  assert.equal(assessment.decision_required,true);
  delete f.runtime.execution.advisor_reconciliation;
  fs.writeFileSync(f.runtimePath,JSON.stringify(f.runtime));
  const unenrolled=completionAssessment(f.root,f.workflowId);
  assert.equal(unenrolled.raw_verdict.status,'not_enrolled');
  assert.ok(unenrolled.items.some(item=>item.id===warning.occurrence_id && item.kind==='warning'));
});

function decisionFixture(f, item, assessment, approvalChanges={}) {
  const put=(name,value)=>{
    const ref=`.agents/orchestration/runtime/${f.workflowId}-evidence/${name}.json`;
    const raw=Buffer.from(JSON.stringify(value));
    fs.writeFileSync(path.join(f.root,ref),raw);
    return {ref,sha256:crypto.createHash('sha256').update(raw).digest('hex')};
  };
  const snapshot=put('assessment',assessment);
  const approval=put('approval',{contract:'advisor-item-approval/v1',workflow_id:f.workflowId,
    profile_pin:assessment.profile_pin,key:item.key,evidence_digest:item.evidence_digest,
    action:'acknowledge',source:'user',user_message:'I acknowledge',...approvalChanges});
  const entry={key:item.key,evidence_digest:item.evidence_digest,action:'acknowledge',
    approval_verbatim:'I acknowledge',approval_ref:approval};
  const decision={contract:'advisor-completion-decision/v1',workflow_id:f.workflowId,
    profile_pin:assessment.profile_pin,assessment:snapshot,items:[entry]};
  return {put,entry,decision,pointer:put('decision',decision)};
}

test('user acknowledgement settles exact warning while repair evidence alone does not', t => {
  const f=fixture(t);
  const warning=recordWarning(f.root,{workflow_id:f.workflowId,category:'D1',
    reason:'repair_required',correlation:{call_id:'resolution-test'}});
  const original=workflowInventory(f.root,f.workflowId).records.find(r=>r.occurrence_id===warning.occurrence_id);
  const ref=`.agents/orchestration/runtime/${f.workflowId}-evidence/repair.json`;
  fs.writeFileSync(path.join(f.root,ref),JSON.stringify({contract:'advisor-warning-repair-evidence/v1',
    workflow_id:f.workflowId,occurrence_id:warning.occurrence_id,warning_sha256:original.record_sha256}));
  const assessment=completionAssessment(f.root,f.workflowId);
  const item=assessment.items.find(i=>i.id===warning.occurrence_id);
  assert.ok(item);
  const {pointer}=decisionFixture(f,item,assessment);
  run(['workflow-answer','--root',f.root,'--workflow-id',f.workflowId,'--decision',pointer.ref]);
  const settled=completionAssessment(f.root,f.workflowId);
  assert.ok(settled.settled_warnings.some(w=>w.occurrence_id===warning.occurrence_id && w.basis==='user_acknowledgement'));
  assert.ok(!settled.items.some(i=>i.id===warning.occurrence_id));
  f.runtime.execution.review_cycle++;
  fs.writeFileSync(f.runtimePath,JSON.stringify(f.runtime));
  const reopened=completionAssessment(f.root,f.workflowId).items.find(i=>i.id===warning.occurrence_id);
  assert.ok(reopened);
  assert.notEqual(reopened.key,item.key);
  assert.deepEqual(workflowInventory(f.root,f.workflowId).records.find(r=>r.occurrence_id===warning.occurrence_id),original);
});

test('user acknowledgement scope excludes retired enforce and observe modes, which are never evaluated as enrolled', t => {
  const f=fixture(t);
  for (const mode of ['enforce','observe']) {
    f.runtime.execution.advisor_reconciliation={mode,
      ledger_ref:`.agents/orchestration/runtime/${f.workflowId}-evidence/advisor-concerns.json`};
    fs.writeFileSync(f.runtimePath,JSON.stringify(f.runtime));
    const verdict=completionAssessment(f.root,f.workflowId).raw_verdict;
    assert.ok(!(verdict.problems||[]).includes('omp_runtime_certification_not_implemented'),
      `${mode} must not be evaluated by the retired enforce completion verdict`);
    assert.notEqual(verdict.status,'pass',`${mode} must never pass`);
  }
});

test('checkpoint assessments retain D2 D3 and D5 warnings while the verdict has open problems', t => {
  const f=fixture(t);
  const warnings=['D2','D3','D5'].map(category=>recordWarning(f.root,
    {workflow_id:f.workflowId,category,reason:'unresolved',correlation:{call_id:`checkpoint-${category}`}}));
  const assessment=completionAssessment(f.root,f.workflowId);
  assert.equal(assessment.decision_required,true);
  for(const warning of warnings) assert.ok(assessment.items.some(i=>i.id===warning.occurrence_id && i.kind==='warning'));
});

test('mixed acknowledgement and defer and forged approvals are refused', t => {
  const f=fixture(t);
  const warning=recordWarning(f.root,{workflow_id:f.workflowId,category:'D1',reason:'unresolved'});
  const assessment=completionAssessment(f.root,f.workflowId);
  const item=assessment.items.find(i=>i.id===warning.occurrence_id);
  const valid=decisionFixture(f,item,assessment);
  const mixed=valid.put('mixed',{...valid.decision,items:[valid.entry,{...valid.entry,action:'defer'}]});
  assert.throws(()=>approvedCompletionItems(f.root,f.runtime,assessment.items,mixed),/acknowledgement_decision_must_be_separate/);
  for(const change of [{source:'agent'},{evidence_digest:'0'.repeat(64)}]) {
    const forged=decisionFixture(f,item,assessment,change);
    assert.throws(()=>approvedCompletionItems(f.root,f.runtime,assessment.items,forged.pointer),/individual_user_approval_mismatch/);
    assert.ok(completionAssessment(f.root,f.workflowId,{decision_pointer:forged.pointer}).items.some(i=>i.id===warning.occurrence_id));
  }
});

test('acknowledging a non-warning item is refused', t => {
  const f=fixture(t);
  const assessment=completionAssessment(f.root,f.workflowId);
  const item=assessment.items.find(i=>i.kind!=='warning');
  assert.ok(item);
  const {pointer}=decisionFixture(f,item,assessment);
  assert.throws(()=>approvedCompletionItems(f.root,f.runtime,assessment.items,pointer),/recorded_acknowledgement_not_eligible/);
});

test('D4 lifecycle warning settles only after matching terminal child evidence', t => {
  const f=fixture(t);
  const warning=recordWarning(f.root,{workflow_id:f.workflowId,category:'D4',
    reason:'late_or_unpersisted_lifecycle_not_associated',
    correlation:{call_id:'late-call',child_id:'child-1',index:0}});
  assert.ok(completionAssessment(f.root,f.workflowId).items.some(i=>i.id===warning.occurrence_id));
  const child=path.join(f.sessionRoot,'child.jsonl');
  fs.writeFileSync(child,'{}\n');
  const ledger=loadLedger(f.root,f.workflowId);
  recordNativeDispatches(ledger,'late-call',[{agent:'tester'}]);
  recordNativeChildLifecycle(ledger,{agent:'tester',status:'started',id:'child-1',
    parentToolCallId:'late-call',index:0,sessionFile:child});
  saveLedger(f.root,ledger);
  assert.ok(completionAssessment(f.root,f.workflowId).items.some(i=>i.id===warning.occurrence_id));
  const updated=loadLedger(f.root,f.workflowId);
  recordNativeChildLifecycle(updated,{agent:'tester',status:'completed',id:'child-1',
    parentToolCallId:'late-call',index:0,sessionFile:child});
  saveLedger(f.root,updated);
  const assessment=completionAssessment(f.root,f.workflowId);
  assert.ok(!assessment.items.some(i=>i.id===warning.occurrence_id));
  assert.ok(assessment.settled_warnings.some(w=>w.occurrence_id===warning.occurrence_id && w.basis==='ledger_lifecycle_recorded'));
});

test('read-only source check flags late append and same-size transcript replacement',t=>{
  const f=fixture(t);
  assert.deepEqual(transcriptDriftIssues(f.ledger),[]);
  fs.appendFileSync(f.advice,'{"type":"message"}\n');
  assert.match(transcriptDriftIssues(f.ledger).join(','),/advisor_transcript_changed/);
  collect(f.ledger);
  assert.deepEqual(transcriptDriftIssues(f.ledger),[]);
  const bytes=fs.readFileSync(f.advice,'utf8');
  fs.writeFileSync(f.advice,bytes.replace('message','messAge'));
  assert.match(transcriptDriftIssues(f.ledger).join(','),/advisor_transcript_changed/);
});

test('new advisor transcript not yet scanned invalidates terminal check',t=>{
  const f=fixture(t);
  fs.writeFileSync(path.join(f.sessionRoot,'main','__advisor.other.jsonl'),'{}\n');
  assert.match(transcriptDriftIssues(f.ledger).join(','),/unscanned_advisor_file/);
});

test('new session and expected redispatch cannot become false-green',t=>{
  const f=fixture(t);
  f.ledger.inventory.expected_dispatch_ids=['redo_1'];
  assert.match(transcriptDriftIssues(f.ledger).join(','),/dispatch_unmapped:redo_1/);
  f.ledger.inventory.sessions[0].advisor_state='unknown';
  assert.match(transcriptDriftIssues(f.ledger).join(','),/advisor_state_unknown/);
});

test('checkpoint without a native reviewer marker never returns pass, even with forged attestation flags',t=>{
  const f=fixture(t);
  f.ledger.inventory.attestation='verified';
  f.ledger.inventory.dispatch_index={exhaustive:true,gaps:[]};
  f.ledger.inventory.sessions[0].settlement='verified';
  f.ledger.checkpoint.source_attestation='verified';
  const r=checkpointVerdict(f.root,f.ledger,f.runtime);
  assert.equal(r.status,'incomplete');
  assert(r.problems.includes('reviewer_completion_marker_missing'));
  assert(r.coverage_warnings.includes('native_advisor_delivery_and_settlement_not_certified'));
});

test('completion assessment exposes the incomplete checkpoint decision without changing evidence',t=>{
  const f=fixture(t);
  const ledgerFile=path.join(f.dir,`${f.workflowId}-evidence/advisor-concerns.json`);
  const before=fs.readFileSync(ledgerFile);
  let result, diagnostic;
  try {
    result=run(['completion-assessment','--root',f.root,'--workflow-id',f.workflowId]);
  } catch (error) {
    diagnostic=error.message;
  }
  assert.ok(result, `completion-assessment must be available: ${diagnostic}`);
  assert.equal(result.decision_required,true);
  assert.deepEqual(fs.readFileSync(ledgerFile),before);
});

test('CLI check is read-only and fails closed for checkpoint mode',t=>{
  const f=fixture(t);
  const ledgerFile=path.join(f.dir,`${f.workflowId}-evidence/advisor-concerns.json`);
  const before=fs.readFileSync(ledgerFile);
  const res=run(['check','--root',f.root,'--workflow-id',f.workflowId]);
  assert.equal(res.mode,'checkpoint');
  assert.equal(res.status,'incomplete');
  assert(res.problems.includes('reviewer_completion_marker_missing'));
  assert.deepEqual(fs.readFileSync(ledgerFile),before);
});

test('main session_stop does not veto incomplete checkpoint or DIRECT',async t=>{
  const f=fixture(t);
  const handles=new Map();
  advisorReconciliationGate({on:(name,fn)=>handles.set(name,fn)});
  const stop=handles.get('session_stop');
  const ctx={agent:{kind:'main'},cwd:f.root,sessionManager:{getSessionFile:()=>f.mainSession}};
  assert.equal(await stop({}, {...ctx, agent:{kind:'sub'}}),undefined);
  assert.equal(await stop({}, {...ctx,sessionManager:{getSessionFile:()=>path.join(f.root,'different.jsonl')}}),undefined);
  // running workflow: the preterminal phase is not blocked from continuing its work.
  assert.equal(await stop({},ctx),undefined);
  f.runtime.status='completed';f.runtime.current_state='COMPLETED';
  fs.writeFileSync(f.runtimePath,JSON.stringify(f.runtime));
  assert.equal(await stop({},ctx),undefined);
});

test('session_stop skips cancelled checkpoint assessments but not active ones', async t => {
  const f = fixture(t);
  f.runtime.status = 'cancelled';
  f.runtime.current_state = 'CANCELLED';
  fs.writeFileSync(f.runtimePath, JSON.stringify(f.runtime));
  assert.equal(run(['completion-assessment','--root',f.root,'--workflow-id',f.workflowId]).decision_required, true);
  const inventoryDir = path.join(f.dir, `${f.workflowId}-evidence`, 'advisor-inventory');
  const inventoryFiles = () => fs.existsSync(inventoryDir) ? fs.readdirSync(inventoryDir, {recursive:true}).sort() : [];
  const before = inventoryFiles();
  const notifications = [];
  const events = new Map();
  advisorReconciliationGate({on:(event,fn)=>events.set(event,fn)});
  const ctx = {
    agent:{kind:'main'}, cwd:f.root,
    sessionManager:{getSessionFile:()=>f.mainSession},
    ui:{notify:(message,level)=>notifications.push({message,level})},
  };
  const assessmentNotifications = () => notifications.filter(({message}) => {
    try { return JSON.parse(message).contract === 'advisor-completion-assessment/v1'; }
    catch { return false; }
  });

  const cancelledResult = await events.get('session_stop')({},ctx);
  const cancelledNotifications = assessmentNotifications().length;
  const afterCancelled = inventoryFiles();

  notifications.length = 0;
  f.runtime.status = 'running';
  f.runtime.current_state = 'CODE_REVIEW';
  fs.writeFileSync(f.runtimePath, JSON.stringify(f.runtime));
  assert.equal(await events.get('session_stop')({},ctx), undefined);
  assert.equal(assessmentNotifications().length, 1, 'active checkpoint must notify');

  assert.equal(cancelledResult, undefined);
  assert.equal(cancelledNotifications, 0, 'cancelled checkpoint must not notify');
  assert.deepEqual(afterCancelled, before, 'cancelled checkpoint must not create inventory files');
});

test('an unsafe or unreadable approved file refuses fingerprint',t=>{
  const f=fixture(t);
  const approved=file=>({approval:{approved_scope:[file]}});
  assert.throws(()=>workspaceFingerprint(f.root,approved('../escape.txt')),/unsafe_session_ref/);
  assert.throws(()=>workspaceFingerprint(f.root,approved('.agents')),/missing_or_unsafe_source/);
});

test('terminal stop hook is read-only even when ledger writer lock exists',async t=>{
  const f=fixture(t);
  f.runtime.status='completed';f.runtime.current_state='COMPLETED';
  fs.writeFileSync(f.runtimePath,JSON.stringify(f.runtime));
  const lock=path.join(f.dir,`${f.workflowId}-evidence/advisor-concerns.json.lock`);
  fs.writeFileSync(lock,'locked');
  const events=new Map();advisorReconciliationGate({on:(event,fn)=>events.set(event,fn)});
  assert.equal(await events.get('session_stop')({}, {agent:{kind:'main'},cwd:f.root,sessionManager:{getSessionFile:()=>f.mainSession}}),undefined);
  assert.equal(fs.readFileSync(lock,'utf8'),'locked');
});

test('one reconciliation per completed review event; duplicate invocation neither scans nor writes', t => {
  const f = fixture(t, { enrolled: false });
  const argv = ['--root', f.root, '--workflow-id', f.workflowId];
  const ledgerFile = path.join(f.dir, `${f.workflowId}-evidence/advisor-concerns.json`);
  const first = run(['reconcile', ...argv]);
  assert.equal(first.status, 'reconciled');
  assert.equal(first.review_cycle, 1);
  const initial = fs.readFileSync(ledgerFile);
  const payload = {type:'message', id:'late_m1', message:{role:'assistant',content:[
    {type:'toolCall', id:'call_late_m1', name:'advise', arguments:{severity:'concern',note:'### Late finding\n🎯 **Target:** order.handler\n⚠️ **Issue:** duplicate execution\n🔎 **Evidence:** observed | test\n💥 **Impact:** two writes\n🛠️ **Action:** verify guard'}}
  ]}};
  fs.appendFileSync(f.advice, JSON.stringify(payload) + '\n');
  const repeated = run(['reconcile', ...argv]);
  assert.equal(repeated.status, 'already_reconciled');
  assert.deepEqual(fs.readFileSync(ledgerFile), initial, 'same review cannot silently rescan or rewrite');
  assert.match(transcriptDriftIssues(loadLedger(f.root, f.workflowId)).join(','), /advisor_transcript_changed/);
  f.runtime.execution.review_cycle = 2;
  fs.writeFileSync(f.runtimePath, JSON.stringify(f.runtime));
  const second = run(['reconcile', ...argv]);
  assert.equal(second.status, 'reconciled');
  assert.notEqual(second.event_id, first.event_id);
  const nextLedger = loadLedger(f.root, f.workflowId);
  assert.equal(nextLedger.concerns.length, 1);
  assert.equal(nextLedger.checkpoint.reconciliation.completed, true);
});

test('session_stop never collects or writes for running and unenrolled workflows', async t => {
  const f = fixture(t, { enrolled: false });
  const argv = ['--root', f.root, '--workflow-id', f.workflowId];
  run(['reconcile', ...argv]);
  const ledgerFile = path.join(f.dir, `${f.workflowId}-evidence/advisor-concerns.json`);
  const before = fs.readFileSync(ledgerFile);
  fs.appendFileSync(f.advice, '{"type":"message"}\n');
  const events = new Map();
  advisorReconciliationGate({on:(event,fn)=>events.set(event,fn)});
  const ctx = {agent:{kind:'main'},cwd:f.root,sessionManager:{getSessionFile:()=>f.mainSession}};
  assert.equal(await events.get('session_stop')({},ctx), undefined);
  assert.deepEqual(fs.readFileSync(ledgerFile), before);
  f.runtime.status = 'completed'; f.runtime.current_state = 'COMPLETED';
  fs.writeFileSync(f.runtimePath,JSON.stringify(f.runtime));
  assert.equal(await events.get('session_stop')({},ctx), undefined);
  assert.deepEqual(fs.readFileSync(ledgerFile), before);
});

test('p1-v010: checkpoint assessment and decisions resolve by workflow ID without session binding', t => {
  const root = fs.mkdtempSync(path.join(os.tmpdir(), 'ar-p1-'));
  t.after(() => fs.rmSync(root, { recursive: true, force: true }));
  const workflowId = 'P1_BATCH_C';
  const runtimeDir = path.join(root, '.agents', 'orchestration', 'runtime');
  const evidenceDir = path.join(runtimeDir, `${workflowId}-evidence`);
  fs.mkdirSync(evidenceDir, { recursive: true });
  const ledgerRef = `.agents/orchestration/runtime/${workflowId}-evidence/advisor-concerns.json`;
  const runtime = {
    workflow_id: workflowId, workflow_name: 'wf_quick_update', workflow_definition_version: 6,
    current_state: 'CODE_REVIEW', active_agent: 'code_reviewer', status: 'running',
    approval: { status: 'approved' }, history: [], artifacts: {},
    metadata: { raw_context: { agent_outputs: [] } },
    execution: { review_cycle: 0, advisor_reconciliation: { mode: 'checkpoint', ledger_ref: ledgerRef } }
  };
  fs.writeFileSync(path.join(runtimeDir, `${workflowId}.json`), JSON.stringify(runtime));
  saveLedger(root, newLedger(workflowId));
  const ledgerFile = path.join(root, ledgerRef);
  const before = fs.readFileSync(ledgerFile);
  const assessment = completionAssessment(root, workflowId);
  assert.equal(assessment.workflow_id, workflowId);
  assert.equal(assessment.completion_profile, null);
  assert.deepEqual(fs.readFileSync(ledgerFile), before,
    'workflow-scoped assessment must be read-only and need no main-session selection');
});

// S4 A1f: a checkpoint that passes through reconcile + check, then judged against later edits.
function s4Reviewed(t, {workflowName='wf_quick_update', state='CODE_REVIEW', approvedScope=['src/a.txt','src/untracked.log']}={}) {
  const f=fixture(t);
  f.runtime.workflow_name=workflowName;f.runtime.current_state=state;
  if(approvedScope) f.runtime.approval.approved_scope=approvedScope;
  fs.writeFileSync(f.runtimePath,JSON.stringify(f.runtime));
  for(const args of [['init','-q'],['config','user.email','test@example.invalid'],['config','user.name','test']])
    assert.equal(call(args,f.root).status,0);
  fs.mkdirSync(path.join(f.root,'src'));
  for(const [name,text] of [['.gitignore','sessions/\n'],['src/a.txt','approved\n'],['other.txt','outside\n']])
    fs.writeFileSync(path.join(f.root,name),text);
  assert.equal(call(['add','.gitignore','src/a.txt','other.txt'],f.root).status,0);
  assert.equal(call(['commit','-qm','initial'],f.root).status,0);
  fs.writeFileSync(path.join(f.root,'src/untracked.log'),'approved untracked\n');
  const ledger=loadLedger(f.root,f.workflowId);
  recordReviewerLifecycle(ledger,state,{agent:'code_reviewer',status:'completed',id:'reviewer-1',index:0,
    parentToolCallId:'review-tool',sessionFile:path.join(f.sessionRoot,'reviewer-1.jsonl')},0);
  saveLedger(f.root,ledger);
  const args=['--root',f.root,'--workflow-id',f.workflowId];
  assert.equal(run(['reconcile',...args]).status,'reconciled');
  const check=()=>run(['check',...args]);
  const control=check();
  assert.equal(control.status,'pass',JSON.stringify(control));
  return {...f,check};
}

test('S4 A1f edits outside the approved list keep the checkpoint passing', t => {
  const f=s4Reviewed(t);
  fs.writeFileSync(path.join(f.root,'other.txt'),'changed outside\n');
  fs.writeFileSync(path.join(f.root,'untracked.log'),'new outside\n');
  const result=f.check();
  assert.equal(result.status,'pass',JSON.stringify(result.problems));
});

test('S4 A1f editing an approved tracked or untracked file reports workspace_changed_since_review', t => {
  for (const file of ['src/a.txt','src/untracked.log']) {
    const f=s4Reviewed(t);
    fs.writeFileSync(path.join(f.root,file),'changed approved\n');
    assert(f.check().problems.includes('workspace_changed_since_review'),file);
  }
});

test('S4 A1f DIFF_REVIEW without a file list passes with a coverage warning', t => {
  const f=s4Reviewed(t,{workflowName:'wf_code_review',state:'DIFF_REVIEW',approvedScope:null});
  const result=f.check();
  assert.equal(result.status,'pass',JSON.stringify(result.problems));
  assert(result.coverage_warnings.includes('file_freshness_not_checked_no_approved_paths'),
    JSON.stringify(result.coverage_warnings));
});

test('S4 A1f DIFF_REVIEW without a file list still refuses a changed report or transcript', t => {
  const report=s4Reviewed(t,{workflowName:'wf_code_review',state:'DIFF_REVIEW',approvedScope:null});
  fs.writeFileSync(path.join(report.root,report.runtime.artifacts.review_report),'changed report\n');
  assert.notEqual(report.check().status,'pass');
  const transcript=s4Reviewed(t,{workflowName:'wf_code_review',state:'DIFF_REVIEW',approvedScope:null});
  fs.appendFileSync(transcript.advice,'{"type":"message"}\n');
  assert.notEqual(transcript.check().status,'pass');
});

test('terminal checkpoint rejects missing one-shot review event receipt', t => {
  const f = fixture(t, { enrolled: false });
  const checkpointRuntime = { ...f.runtime, execution: { ...f.runtime.execution, advisor_reconciliation: {
    mode: 'checkpoint', ledger_ref: `.agents/orchestration/runtime/${f.workflowId}-evidence/advisor-concerns.json` } } };
  const noReceipt = checkpointVerdict(f.root, f.ledger, checkpointRuntime);
  assert(noReceipt.problems.includes('post_review_reconciliation_receipt_missing_or_invalid'));
  run(['reconcile', '--root', f.root, '--workflow-id', f.workflowId]);
  const receipt = loadLedger(f.root, f.workflowId);
  const verdict = checkpointVerdict(f.root, receipt, checkpointRuntime);
  assert.equal(verdict.problems.includes('post_review_reconciliation_receipt_missing_or_invalid'),false);
  assert.equal(verdict.status, 'incomplete'); // the native reviewer marker is still unavailable
  assert(verdict.problems.includes('reviewer_completion_marker_missing'));
});
