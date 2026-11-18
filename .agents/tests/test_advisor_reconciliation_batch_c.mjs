import assert from 'node:assert/strict';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { spawnSync } from 'node:child_process';
import { test } from 'node:test';
import { newLedger, registerInventory, collect, markAcceptedReview, saveLedger, loadLedger } from '../scripts/advisor-reconciliation-core.mjs';
import { transcriptDriftIssues, completionVerdict, workspaceFingerprint } from '../scripts/advisor-reconciliation-enforcement.mjs';
import advisorReconciliationGate from '../../.omp/extensions/advisor-reconciliation-gate.mjs';
import { run } from '../scripts/advisor-reconcile.mjs';

function fixture(t) {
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
  const runtime={workflow_id:workflowId,workflow_name:'wf_quick_update',status:'running',current_state:'CODE_REVIEW',artifacts:{review_report:reviewRef},approval:{status:'approved'},testing:{cycle:1},execution:{review_cycle:1,advisor_reconciliation:{mode:'enforce',ledger_ref:`.agents/orchestration/runtime/${workflowId}-evidence/advisor-concerns.json`}}};
  const runtimePath=path.join(dir,`${workflowId}.json`);
  fs.writeFileSync(runtimePath,JSON.stringify(runtime));
  markAcceptedReview(root,ledger,runtime);
  saveLedger(root,ledger);
  return {root,sessionRoot,mainSession,advice,dir,ledger,workflowId,runtime,runtimePath};
}
const call=(args,cwd)=>spawnSync('git',args,{cwd,encoding:'utf8'});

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

test('enforce without trusted OMP ancestry/settlement never returns pass, even with forged flags',t=>{
  const f=fixture(t);
  f.ledger.inventory.attestation='verified';
  f.ledger.inventory.dispatch_index={exhaustive:true,gaps:[]};
  f.ledger.inventory.sessions[0].settlement='verified';
  f.ledger.checkpoint.source_attestation='verified';
  const r=completionVerdict(f.root,f.ledger,f.runtime);
  assert.equal(r.status,'incomplete');
  assert(r.problems.includes('omp_runtime_certification_not_implemented'));
});

test('CLI check is read-only and fails closed for enforce mode',t=>{
  const f=fixture(t);
  const ledgerFile=path.join(f.dir,`${f.workflowId}-evidence/advisor-concerns.json`);
  const before=fs.readFileSync(ledgerFile);
  const res=run(['check','--root',f.root,'--workflow-id',f.workflowId]);
  assert.equal(res.status,'incomplete');
  assert(res.problems.includes('omp_runtime_certification_not_implemented'));
  assert.deepEqual(fs.readFileSync(ledgerFile),before);
});

test('main session_stop explicitly blocks opted-in terminal runtime, not DIRECT',async t=>{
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
  const blocked=await stop({},ctx);
  assert.equal(blocked?.decision,'block');
  assert.match(blocked.reason,/Advisor reconciliation/);
});

test('workspace fingerprint catches content edits without HEAD movement',t=>{
  const f=fixture(t);
  assert.equal(call(['init','-q'],f.root).status,0);
  assert.equal(call(['config','user.email','test@example.invalid'],f.root).status,0);
  assert.equal(call(['config','user.name','test'],f.root).status,0);
  const tracked=path.join(f.root,'source.txt');fs.writeFileSync(tracked,'old\n');
  assert.equal(call(['add','source.txt'],f.root).status,0);
  assert.equal(call(['commit','-qm','initial'],f.root).status,0);
  const initial=workspaceFingerprint(f.root);
  fs.writeFileSync(tracked,'new\n');
  const changed=workspaceFingerprint(f.root);
  assert.notEqual(initial,changed);
  const untracked=path.join(f.root,'different.log');fs.writeFileSync(untracked,'X\n');
  const withUntracked=workspaceFingerprint(f.root);
  fs.writeFileSync(untracked,'Y\n');
  assert.notEqual(workspaceFingerprint(f.root),withUntracked);
});

test('unknown or unavailable git snapshot refuses fingerprint',t=>{
  const f=fixture(t);
  assert.throws(()=>workspaceFingerprint(f.root),/git_snapshot_unavailable/);
});

test('terminal stop hook is read-only even when ledger writer lock exists',async t=>{
  const f=fixture(t);
  f.runtime.status='completed';f.runtime.current_state='COMPLETED';
  fs.writeFileSync(f.runtimePath,JSON.stringify(f.runtime));
  const lock=path.join(f.dir,`${f.workflowId}-evidence/advisor-concerns.json.lock`);
  fs.writeFileSync(lock,'locked');
  const events=new Map();advisorReconciliationGate({on:(event,fn)=>events.set(event,fn)});
  const verdict=await events.get('session_stop')({}, {agent:{kind:'main'},cwd:f.root,sessionManager:{getSessionFile:()=>f.mainSession}});
  assert.equal(verdict?.decision,'block');
  assert.match(verdict.reason,/Advisor reconciliation incomplete/);
});

test('workspace snapshot excludes generated workflow ledger housekeeping',t=>{
  const f=fixture(t);
  assert.equal(call(['init','-q'],f.root).status,0);
  assert.equal(call(['config','user.email','test@example.invalid'],f.root).status,0);
  assert.equal(call(['config','user.name','test'],f.root).status,0);
  fs.writeFileSync(path.join(f.root,'README.md'),'hello\n');
  assert.equal(call(['add','README.md'],f.root).status,0);
  assert.equal(call(['commit','-qm','initial'],f.root).status,0);
  const old=workspaceFingerprint(f.root);
  const internal=path.join(f.dir,`${f.workflowId}-evidence/advisor-concerns.json`);
  fs.writeFileSync(internal,'{"new":true}\n');
  assert.equal(workspaceFingerprint(f.root),old);
});

test('one reconciliation per completed review event; duplicate invocation neither scans nor writes', t => {
  const f = fixture(t);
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

test('session_stop never collects or writes for running and observe-only workflows', async t => {
  const f = fixture(t);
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
  f.runtime.execution.advisor_reconciliation.mode = 'observe';
  fs.writeFileSync(f.runtimePath,JSON.stringify(f.runtime));
  assert.equal(await events.get('session_stop')({},ctx), undefined);
  assert.deepEqual(fs.readFileSync(ledgerFile), before);
});

test('terminal enforcement rejects missing one-shot review event receipt', t => {
  const f = fixture(t);
  const noReceipt = completionVerdict(f.root, f.ledger, f.runtime);
  assert(noReceipt.problems.includes('post_review_reconciliation_receipt_missing_or_invalid'));
  run(['reconcile', '--root', f.root, '--workflow-id', f.workflowId]);
  const receipt = loadLedger(f.root, f.workflowId);
  assert.equal(completionVerdict(f.root, receipt, f.runtime).problems.includes('post_review_reconciliation_receipt_missing_or_invalid'),false);
  assert.equal(completionVerdict(f.root, receipt, f.runtime).status, 'incomplete'); // runtime proof is still unavailable
});
