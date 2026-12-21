import assert from 'node:assert/strict';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { spawnSync } from 'node:child_process';
import { test } from 'node:test';
import { run } from '../scripts/advisor-reconcile.mjs';
import {
  loadLedger, newLedger, registerInventory, recordReviewerLifecycle,
  saveLedger, markAcceptedReview, unresolvedConcerns
} from '../scripts/advisor-reconciliation-core.mjs';
import { advisorConcernReportStatus } from '../scripts/advisor-reconciliation-report.mjs';

function fixture(t, { inventory = true } = {}) {
  const root = fs.mkdtempSync(path.join(os.tmpdir(), 'advisor-report-'));
  t.after(() => fs.rmSync(root, { recursive: true, force: true }));
  const workflowId = 'REPORT_1';
  const dir = path.join(root, '.agents', 'orchestration', 'runtime', workflowId+'-evidence');
  fs.mkdirSync(dir, { recursive:true });
  const sessions = path.join(root, 'sessions');
  fs.mkdirSync(path.join(sessions, 'main'), {recursive:true});
  fs.writeFileSync(path.join(sessions, 'main.jsonl'), '{"type":"session"}\n');
  const note = (id, target, severity) => JSON.stringify({
    type:'message', id, message:{role:'assistant',content:[{
      type:'toolCall', id:'call-'+id, name:'advise', arguments:{
        severity, note:`**Target:** ${target}\n**Issue:** duplicate billing\n**Evidence:** review evidence\n**Impact:** money\n**Action:** idempotency`
      }
    }]}
  });
  const advisorFile = path.join(sessions, 'main', '__advisor.jsonl');
  fs.writeFileSync(advisorFile,
    '{"type":"session"}\n'+note('first', 'PaymentService', 'concern')+'\n'+
    note('second','InvoiceService','blocker')+'\n');
  const reviewRef = `.agents/orchestration/runtime/${workflowId}-evidence/review.json`;
  const proofRef = `.agents/orchestration/runtime/${workflowId}-evidence/test.json`;
  const approvalRef = `.agents/orchestration/runtime/${workflowId}-evidence/approval.json`;
  for(const [name,content] of [['review.json','{"accepted":true}\n'],
    ['test.json','{"passed":true}\n'],['approval.json','{"approved":true,"actor":"reviewer"}\n']])
    fs.writeFileSync(path.join(dir,name),content);
  const runtime = {
    workflow_id: workflowId, workflow_name:'wf_quick_update',status:'running',
    current_state:'CODE_REVIEW',
    execution:{review_cycle:1,advisor_reconciliation:{mode:'checkpoint',
      ledger_ref:`.agents/orchestration/runtime/${workflowId}-evidence/advisor-concerns.json`}},
    artifacts:{review_report:reviewRef,test_report:proofRef},testing:{cycle:1},
    approval:{status:'approved'},metadata:{raw_context:{agent_outputs:[]}}
  };
  const runtimePath=path.join(root,'.agents','orchestration','runtime',workflowId+'.json');
  const saveRuntime=()=>fs.writeFileSync(runtimePath,JSON.stringify(runtime));
  saveRuntime();
  const git = args=>spawnSync('git',args,{cwd:root,encoding:'utf8'});
  assert.equal(git(['init','-q']).status,0);
  assert.equal(git(['-c','user.name=Test','-c','user.email=test@example.invalid',
    'commit','--allow-empty','-qm','baseline']).status,0);
  const ledger=newLedger(workflowId);
  if(inventory)registerInventory(ledger,{sessions_root:sessions,expected_dispatch_ids:[],
    sessions:[{session_id:'main1',kind:'main',role:'main',
      advisor_state:'enabled',session_file:'main.jsonl'}]});
  recordReviewerLifecycle(ledger,'CODE_REVIEW',{
    agent:'code_reviewer',id:'reviewer-1',status:'completed',index:0,
    parentToolCallId:'task-review',sessionFile:path.join(sessions,'reviewer.jsonl')
  },0);
  saveLedger(root,ledger);
  const args=['--root',root,'--workflow-id',workflowId];
  const command=(action,...extra)=>run([action,...args,...extra]);
  const reportRef=`.agents/orchestration/runtime/${workflowId}-evidence/advisor-reconciliation-report.html`;
  const reportFile=path.join(root,reportRef);
  const ledgerFile=path.join(dir,'advisor-concerns.json');
  const decide=(concern_id, body)=>{
    const candidate=path.join(root,'decision.json');
    fs.writeFileSync(candidate,JSON.stringify({concern_id,...body}));
    try{return command('decide','--decision',candidate);}
    finally{fs.unlinkSync(candidate);}
  };
  return {root,workflowId,command,reportRef,reportFile,ledgerFile,saveRuntime,runtime,
    reviewRef,proofRef,approvalRef,decide};
}

test('report artifact written after successful reconciliation, includes note statuses and provenance',t=>{
  const f=fixture(t);
  const result=f.command('reconcile');
  assert.equal(result.status,'reconciled');
  assert.equal(result.report_ref,f.reportRef);
  assert.equal(result.report_status,'written');
  const doc=fs.readFileSync(f.reportFile,'utf8');
  assert.match(doc,/Advisor reconciliation/);
  assert.match(doc,/"collection":\{"status":"complete"/);
  assert.match(doc,/"coverage_certified":false/);
  assert.match(doc,/"by_display_status":/);
  assert.match(doc,/"display_status":"UNRESOLVED"/);
  assert.match(doc,/PaymentService/);
  assert.match(doc,/InvoiceService/);
  assert.match(doc,/Original advisor note/);
  assert.match(doc,/Provenance record keys|sources/);
  assert.equal(f.command('check').status,'needs_resolution');
});

test('resolved and explicitly suppressed are distinct dispositions in live report',t=>{
  const f=fixture(t);
  f.command('reconcile');
  const [a,b]=loadLedger(f.root,f.workflowId).concerns;
  assert.equal(f.decide(a.id,{status:'resolved',reason:'Verified through targeted idempotency tests',evidence_refs:[{path:f.proofRef}]}).status,'resolved');
  const suppressed=f.decide(b.id,{status:'suppressed',owner:'review_owner',
    reason:'Approved intentional omission for this release by responsible reviewer',
    approval_ref:f.approvalRef,evidence_refs:[{path:f.approvalRef}]});
  assert.equal(suppressed.status,'suppressed');
  assert.equal(suppressed.report_ref,f.reportRef);
  const ledger=loadLedger(f.root,f.workflowId);
  assert.deepEqual(unresolvedConcerns(ledger),[]);
  assert.equal(ledger.concerns.find(x=>x.id===b.id).resolution.owner,'review_owner');
  const report=fs.readFileSync(f.reportFile,'utf8');
  assert.match(report,/"display_status":"RESOLVED"/);
  assert.match(report,/"display_status":"SUPPRESSED"/);
  assert.match(report,/"owner":"review_owner"/);
  assert.match(report,/Approved intentional omission/);
  assert.match(report,/approval\.json/);
  assert.match(report,/"sha256":"[a-f0-9]{64}"/);
  assert.equal(f.command('check').status,'pass');
});

test('suppression fails closed without explicit owner, approval and workflow-local evidence',t=>{
  const f=fixture(t);
  f.command('reconcile');
  const concern_id=loadLedger(f.root,f.workflowId).concerns[0].id;
  const before=fs.readFileSync(f.ledgerFile);
  for(const invalid of [
    {status:'suppressed',reason:'Intentional omission requires signoff'},
    {status:'suppressed',owner:'owner',reason:'Intentional omission requires signoff',
      evidence_refs:[{path:f.proofRef}]},
    {status:'suppressed',owner:'owner',approval_ref:f.approvalRef,
      reason:'Intentional omission requires signoff',evidence_refs:[{path:f.proofRef}]},
    {status:'suppressed',owner:'owner',approval_ref:'../../unsafe',
      reason:'Intentional omission requires signoff',evidence_refs:[{path:'../../unsafe'}]}
  ])assert.throws(()=>f.decide(concern_id,invalid));
  assert.deepEqual(fs.readFileSync(f.ledgerFile),before);
  assert.equal(loadLedger(f.root,f.workflowId).concerns[0].status,'open');
});

test('new accepted review invalidates old suppression and report displays NEEDS_REVALIDATION',t=>{
  const f=fixture(t);
  f.command('reconcile');
  const id=loadLedger(f.root,f.workflowId).concerns[0].id;
  f.decide(id,{status:'suppressed',owner:'owner',approval_ref:f.approvalRef,
    reason:'Accepted suppression with workflow approval evidence',
    evidence_refs:[{path:f.approvalRef}]});
  f.runtime.execution.review_cycle=2;f.saveRuntime();
  const ledger=loadLedger(f.root,f.workflowId);
  markAcceptedReview(f.root,ledger,f.runtime);
  saveLedger(f.root,ledger);
  const before=fs.readFileSync(f.ledgerFile);
  const result=f.command('report');
  assert.equal(result.status,'report_written');
  assert.deepEqual(fs.readFileSync(f.ledgerFile),before,'report must never mutate ledger');
  const report=fs.readFileSync(f.reportFile,'utf8');
  assert.match(report,/NEEDS_REVALIDATION/);
  assert.equal(advisorConcernReportStatus(loadLedger(f.root,f.workflowId).concerns[0],
    loadLedger(f.root,f.workflowId)),'NEEDS_REVALIDATION');
  assert.notEqual(f.command('check').status,'pass');
});

test('collection incomplete still produces non-green report even with zero known concerns',t=>{
  const f=fixture(t,{inventory:false});
  const result=f.command('reconcile');
  assert.equal(result.status,'collection_incomplete');
  assert.equal(result.report_ref,f.reportRef);
  const doc=fs.readFileSync(f.reportFile,'utf8');
  assert.match(doc,/"collection":\{"status":"incomplete"/);
  assert.match(doc,/"pending_review_state":"pending"/);
  assert.match(doc,/"summary":\{"total":0/);
  assert.match(doc,/inventory_not_registered/);
  assert.doesNotMatch(doc,/"receipt_recorded":true/);
});

test('collection incomplete report for a workflow without advisor enrollment never labels it observe or enforce',t=>{
  const f=fixture(t,{inventory:false});
  assert.equal(f.command('reconcile').status,'collection_incomplete');
  assert.match(fs.readFileSync(f.reportFile,'utf8'),/"mode":"checkpoint"/);
  delete f.runtime.execution.advisor_reconciliation;
  f.saveRuntime();
  assert.equal(f.command('report').status,'report_written');
  const doc=fs.readFileSync(f.reportFile,'utf8');
  assert.match(doc,/"collection":\{"status":"incomplete"/);
  assert.doesNotMatch(doc,/"mode":"(observe|enforce)"/);
  const md=f.command('report','--format','md');
  assert.doesNotMatch(fs.readFileSync(path.join(f.root,md.report_ref),'utf8'),/- Mode: `(observe|enforce)`/);
});

test('same-event replay does not rewrite report, but explicit report regenerates without scans',t=>{
  const f=fixture(t);
  f.command('reconcile');
  const first=fs.readFileSync(f.reportFile);
  const ledgerBefore=fs.readFileSync(f.ledgerFile);
  assert.equal(f.command('reconcile').status,'already_reconciled');
  assert.deepEqual(fs.readFileSync(f.reportFile),first);
  assert.deepEqual(fs.readFileSync(f.ledgerFile),ledgerBefore);
  fs.unlinkSync(f.reportFile);
  assert.equal(f.command('report').status,'report_written');
  assert.equal(fs.existsSync(f.reportFile),true);
  assert.deepEqual(fs.readFileSync(f.ledgerFile),ledgerBefore);
});

test('manual collect recovery refreshes report and does not claim successful receipt',t=>{
  const f=fixture(t);
  f.command('reconcile');
  const result=f.command('collect');
  assert.equal(result.status,'collection_diagnostic');
  assert.equal(result.report_ref,f.reportRef);
  const doc=fs.readFileSync(f.reportFile,'utf8');
  assert.match(doc,/"pending_review_state":"pending"/);
  assert.match(doc,/"receipt_recorded":false/);
  assert.equal(f.command('check').status,'incomplete');
});


test('explicit Markdown export is optional and does not rewrite HTML or ledger',t=>{
  const f=fixture(t);
  f.command('reconcile');
  const original=fs.readFileSync(f.reportFile);
  const before=fs.readFileSync(f.ledgerFile);
  const result=f.command('report','--format','md');
  assert.equal(result.status,'report_written');
  assert.match(result.report_ref,/advisor-reconciliation-report\.md$/);
  const md=fs.readFileSync(path.join(f.root,result.report_ref),'utf8');
  assert.match(md,/# Advisor Reconciliation Report/);
  assert.match(md,/SUPPRESSED is distinct from RESOLVED/);
  assert.deepEqual(fs.readFileSync(f.reportFile),original);
  assert.deepEqual(fs.readFileSync(f.ledgerFile),before);
  assert.throws(()=>f.command('decide','--format','md'),/format is supported only/);
  assert.throws(()=>f.command('report','--format','pdf'),/format must be html or md/);
});

test('a broken report target preserves the committed reconciliation result and CLI status',t=>{
  const f=fixture(t);
  fs.mkdirSync(f.reportFile);
  const result=f.command('reconcile');
  assert.equal(result.status,'reconciled');
  assert.equal(result.report_status,'failed');
  assert.ok(result.report_error);
  assert.equal(loadLedger(f.root,f.workflowId).checkpoint.reconciliation.completed,true);
  assert.throws(()=>f.command('report'),/EISDIR|directory|EPERM|EEXIST/i);
  fs.rmdirSync(f.reportFile);
  assert.equal(f.command('report').report_status,'written');
});

test('missing runtime fails explicit report without synthesizing a default advisor mode',t=>{
  const f=fixture(t);
  f.command('reconcile');
  fs.unlinkSync(path.join(f.root,'.agents','orchestration','runtime',f.workflowId+'.json'));
  assert.throws(()=>f.command('report'),/ENOENT/);
});
