import assert from 'node:assert/strict';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { spawnSync } from 'node:child_process';
import { test } from 'node:test';
import {
  newLedger, loadLedger, registerInventory, recordReviewerLifecycle,
  recordNativeDispatches, recordNativeChildLifecycle, saveLedger
} from '../scripts/advisor-reconciliation-core.mjs';
import { run } from '../scripts/advisor-reconcile.mjs';
import { dispatchCheckpointVerdict } from '../scripts/advisor-reconciliation-enforcement.mjs';

const advice = (id, severity = 'concern') => JSON.stringify({
  type: 'message', id,
  message: { role: 'assistant', content: [{
    type: 'toolCall', id: 'call-'+id, name: 'advise', arguments: {
      severity, note: '**Target:** order.service\\n**Issue:** duplicate mutation\\n**Evidence:** repeated charge\\n**Impact:** billing\\n**Action:** add idempotency'
    }
  }] }
}) + '\n';
const session = (dir, name, lines = ['{"type":"session"}']) => {
  fs.mkdirSync(dir, { recursive: true });
  const file = path.join(dir, name+'.jsonl');
  fs.writeFileSync(file, lines.join('\n')+'\n');
  return file;
};

function fixture(t, { workflowId='F3_CHECKPOINT', mode='checkpoint',
    advisor='enabled', registered=true, metadata=true } = {}) {
  const root = fs.mkdtempSync(path.join(os.tmpdir(), 'advisor-f3-'));
  t.after(() => fs.rmSync(root,{recursive:true,force:true}));
  const sessions = path.join(root, 'sessions');
  session(sessions, 'main');
  const mainAdvisorDir = path.join(sessions, 'main');
  if (advisor === 'enabled') {
    fs.mkdirSync(mainAdvisorDir,{recursive:true});
    fs.writeFileSync(path.join(mainAdvisorDir, '__advisor.jsonl'), '{"type":"session"}\n');
  }
  const evidence = path.join(root,'.agents','orchestration','runtime',workflowId+'-evidence');
  fs.mkdirSync(evidence,{recursive:true});
  const ref = `.agents/orchestration/runtime/${workflowId}-evidence/review.json`;
  const proof = `.agents/orchestration/runtime/${workflowId}-evidence/proof.json`;
  fs.writeFileSync(path.join(root,ref),'{"accepted":true}\n');
  fs.writeFileSync(path.join(root,proof),'{"verified":true}\n');
  const runtime = {
    workflow_id:workflowId, workflow_name:'wf_quick_update',
    current_state:'CODE_REVIEW',status:'running',
    execution:{review_cycle:1,advisor_reconciliation:{
      mode,ledger_ref:`.agents/orchestration/runtime/${workflowId}-evidence/advisor-concerns.json`}},
    artifacts:{review_report:ref,test_report:proof},
    approval:{status:'approved'},testing:{cycle:1}
  };
  if (metadata) runtime.metadata={raw_context:{agent_outputs:[]}};
  const runtimeFile=path.join(root,'.agents','orchestration','runtime',workflowId+'.json');
  const saveRuntime=()=>fs.writeFileSync(runtimeFile,JSON.stringify(runtime));
  saveRuntime();
  const cmd=args=>spawnSync('git',args,{cwd:root,encoding:'utf8'});
  assert.equal(cmd(['init','-q']).status,0);
  assert.equal(cmd(['-c','user.name=StageF3','-c','user.email=f3@example.invalid',
    'commit','--allow-empty','-qm','baseline']).status,0);
  const ledger = newLedger(workflowId);
  if (registered) registerInventory(ledger,{
    sessions_root:sessions,expected_dispatch_ids:[],
    sessions:[{session_id:'main_1',kind:'main',role:'main',
      advisor_state:advisor,session_file:'main.jsonl'}]
  });
  recordReviewerLifecycle(ledger,'CODE_REVIEW',{
    agent:'code_reviewer',status:'completed',id:'reviewer-1',index:0,
    parentToolCallId:'review-tool',sessionFile:path.join(sessions,'reviewer-1.jsonl')
  },0);
  saveLedger(root,ledger);
  const args=['--root',root,'--workflow-id',workflowId];
  const reconcile=()=>run(['reconcile',...args]);
  const check=()=>run(['check',...args]);
  const ledgerFile=path.join(evidence,'advisor-concerns.json');
  return {root,sessions,mainAdvisorDir,evidence,workflowId,ledgerFile,runtime,saveRuntime,ref,proof,
    args,reconcile,check};
}

test('F3 no inventory: collection_incomplete, zero concerns is not a clean checkpoint',t=>{
  const f=fixture(t,{registered:false});
  const result=f.reconcile(),persisted=loadLedger(f.root,f.workflowId);
  assert.equal(result.status,'collection_incomplete');
  assert.equal(result.mode,'checkpoint');
  assert.equal(result.coverage_certified,false);
  assert.equal(result.outstanding.length,0);
  assert.equal(result.collection.status,'incomplete');
  assert(result.collection.known_gaps.includes('inventory_not_registered'));
  assert.equal(persisted.pending_review.state,'pending');
  assert.equal(persisted.checkpoint.reconciliation,undefined);
  assert.equal(f.check().status,'incomplete');
});

test('F3 unknown advisor remains incomplete; a materialized advisor source is refreshed on retry',t=>{
  const f=fixture(t,{advisor:'unknown'});
  const failed=f.reconcile();
  assert.equal(failed.status,'collection_incomplete');
  assert(failed.collection.known_gaps.some(x=>x.startsWith('advisor_state_unknown:')));
  assert.equal(loadLedger(f.root,f.workflowId).pending_review.state,'pending');
  fs.mkdirSync(f.mainAdvisorDir,{recursive:true});
  fs.writeFileSync(path.join(f.mainAdvisorDir,'__advisor.jsonl'),'{"type":"session"}\n');
  const success=f.reconcile();
  assert.equal(success.status,'reconciled');
  assert.equal(success.collection.status,'complete');
  assert.equal(success.collection.sessions_scanned,1);
  const ledger=loadLedger(f.root,f.workflowId);
  assert.equal(ledger.pending_review.state,'acknowledged');
  assert.equal(ledger.inventory.sessions[0].advisor_state,'enabled');
  assert.equal(ledger.checkpoint.reconciliation.collection_status,'complete');
  assert.equal(f.check().status,'pass');
});

test('F3 malformed advisor transcript leaves pending marker and retries after correction',t=>{
  const f=fixture(t);
  const file=path.join(f.mainAdvisorDir,'__advisor.jsonl');
  fs.writeFileSync(file,'{"type":"session"}\nnot json\n');
  assert.equal(f.reconcile().status,'collection_incomplete');
  assert.equal(loadLedger(f.root,f.workflowId).pending_review.state,'pending');
  assert.equal(loadLedger(f.root,f.workflowId).checkpoint.reconciliation,undefined);
  fs.writeFileSync(file,'{"type":"session"}\n');
  assert.equal(f.reconcile().status,'reconciled');
  assert.equal(f.reconcile().status,'already_reconciled');
});

test('F3 missing native child dispatch stays incomplete, then can be recovered by real lifecycle evidence',t=>{
  const f=fixture(t);
  let ledger=loadLedger(f.root,f.workflowId);
  recordNativeDispatches(ledger,'tool-child',[{agent:'implementer'}]);
  saveLedger(f.root,ledger);
  const first=f.reconcile();
  assert.equal(first.status,'collection_incomplete');
  assert(first.collection.known_gaps.some(x=>x.startsWith('missing_dispatch:')));
  const childDir=path.join(f.evidence,'omp-child');
  const child=session(childDir,'child-1');
  fs.mkdirSync(path.join(childDir,'child-1'),{recursive:true});
  fs.writeFileSync(path.join(childDir,'child-1','__advisor.jsonl'),
    '{"type":"session"}\n'+advice('material', 'concern'));
  ledger=loadLedger(f.root,f.workflowId);
  const event={status:'completed',agent:'implementer',id:'child-1',index:0,
    parentToolCallId:'tool-child',sessionFile:child};
  assert.equal(recordNativeChildLifecycle(ledger,event).status,'registered');
  saveLedger(f.root,ledger);
  const success=f.reconcile();
  assert.equal(success.status,'reconciled');
  assert.equal(success.collection.sessions_scanned,2);
  const recorded=loadLedger(f.root,f.workflowId);
  assert.equal(recorded.concerns.length,1);
  assert.equal(f.check().status,'needs_resolution');
  assert.equal(f.check().outstanding.length,1);
  assert.equal(f.check().coverage_certified,false);
});

test('F3 invalid submitted accepted-result index blocks acknowledgement',t=>{
  const f=fixture(t);
  f.runtime.metadata.raw_context.agent_outputs=[{
    result_contract:'result-contract/v1',dispatch_id:'bad_index',
    result_ref:'../../unsafe.json',acceptance_ref:'../../unsafe.json'
  }];
  f.saveRuntime();
  const outcome=f.reconcile();
  assert.equal(outcome.status,'collection_incomplete');
  assert(outcome.dispatch_gaps.includes('invalid_result_index'));
  assert.equal(loadLedger(f.root,f.workflowId).pending_review.state,'pending');
});

test('F3 missing optional agent_outputs index is not a fabricated blocking dispatch gap',t=>{
  const f=fixture(t,{metadata:false});
  const outcome=f.reconcile();
  assert.equal(outcome.status,'reconciled');
  assert.deepEqual(outcome.dispatch_gaps,[]);
  assert.equal(f.check().status,'pass',JSON.stringify(f.check()));
  assert(f.check().coverage_warnings.includes('dispatch_inventory_not_exhaustive'));
});

test('F3 invalid agent_outputs shape is known failure, not optional absence',t=>{
  const f=fixture(t);
  f.runtime.metadata.raw_context.agent_outputs={bad:true};
  f.saveRuntime();
  const result=f.reconcile();
  assert.equal(result.status,'collection_incomplete');
  assert(result.collection.known_gaps.some(x=>x.startsWith('dispatch_inventory_unavailable:')));
});

test('F3 unreadable approved file refuses acknowledgement until workspace is recoverable',t=>{
  const f=fixture(t);
  f.runtime.approval.approved_scope=['.agents'];f.saveRuntime();
  const result=f.reconcile();
  assert.equal(result.status,'collection_incomplete');
  assert(result.collection.known_gaps.includes('workspace_fingerprint_unavailable'));
  assert.equal(loadLedger(f.root,f.workflowId).pending_review.state,'pending');
  assert.equal(f.check().status,'incomplete');
});

test('F3 successful one-shot remains byte-identical and read-only check reports explicit limits',t=>{
  const f=fixture(t);
  const result=f.reconcile();
  assert.equal(result.status,'reconciled');
  assert.equal(result.collection.status,'complete');
  assert.equal(result.coverage_certified,false);
  const saved=fs.readFileSync(f.ledgerFile);
  assert.equal(f.reconcile().status,'already_reconciled');
  const checked=f.check();
  assert.equal(checked.status,'pass',JSON.stringify(checked));
  assert.equal(checked.mode,'checkpoint');
  assert.equal(checked.collection.status,'complete');
  assert.equal(checked.coverage_certified,false);
  assert(checked.coverage_warnings.includes('session_lineage_unverified'));
  assert.deepEqual(fs.readFileSync(f.ledgerFile),saved);
});

test('F3 check refuses pre-F3 completed receipt with no collection proof',t=>{
  const f=fixture(t);
  f.reconcile();
  const ledger=loadLedger(f.root,f.workflowId);
  delete ledger.checkpoint.reconciliation.collection_status;
  saveLedger(f.root,ledger);
  const current=f.check();
  assert.equal(current.status,'incomplete');
  assert(current.problems.includes('collection_receipt_unverified'));
  assert.equal(dispatchCheckpointVerdict(f.root,ledger,f.runtime).status,'blocked');
});

test('F3 explicit collect recovery reopens old acknowledged event without fabricating a new reviewer',t=>{
  const f=fixture(t);
  assert.equal(f.reconcile().status,'reconciled');
  const before=loadLedger(f.root,f.workflowId);
  const priorKey=before.pending_review.invocation_key;
  const retry=run(['collect',...f.args]);
  assert.equal(retry.status,'collection_diagnostic');
  const opened=loadLedger(f.root,f.workflowId);
  assert.equal(opened.pending_review.state,'pending');
  assert.equal(opened.pending_review.invocation_key,priorKey);
  assert.equal(opened.checkpoint.reconciliation.invalidated,'manual_collect');
  assert.equal(f.check().status,'incomplete');
  assert.equal(f.reconcile().status,'reconciled');
  assert.equal(f.reconcile().status,'already_reconciled');
});

test('F3 late advisor append causes stale terminal check but does not auto-rescan',t=>{
  const f=fixture(t);
  f.reconcile();
  fs.appendFileSync(path.join(f.mainAdvisorDir,'__advisor.jsonl'),advice('late-1'));
  const before=fs.readFileSync(f.ledgerFile);
  assert.equal(f.reconcile().status,'already_reconciled');
  const checked=f.check();
  assert.equal(checked.status,'incomplete');
  assert(checked.problems.some(x=>x.startsWith('advisor_transcript_changed:')));
  assert.deepEqual(fs.readFileSync(f.ledgerFile),before);
});

test('F3 no inventory: retired observe and enforce modes never pass and never claim runtime certification',async t=>{
  for (const mode of ['observe','enforce']) {
    await t.test(mode,t0=>{
      const f=fixture(t0,{mode,registered:false});
      let result;
      try { f.reconcile(); result=f.check(); }
      catch (error) {
        // Refusing a retired mode outright is a valid outcome; it must not be the retired certification path.
        assert.doesNotMatch(String(error.message),/omp_runtime_certification_not_implemented/);
        return;
      }
      assert.equal(result.coverage_certified,false);
      assert.notEqual(result.status,'pass');
      assert.ok(!(result.problems||[]).includes('omp_runtime_certification_not_implemented'),
        `retired ${mode} mode must not reach the enforce certification verdict`);
    });
  }
});
