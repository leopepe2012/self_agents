import assert from 'node:assert/strict';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { test } from 'node:test';
import {
  newLedger, saveLedger, loadLedger, markAcceptedReview, reviewCheckpointIssues, applyConcernDisposition,
  collect, registerInventory, syncAcceptedDispatchHints, unresolvedConcerns
} from '../scripts/advisor-reconciliation-core.mjs';
import { run } from '../scripts/advisor-reconcile.mjs';

const NOTE = '### Concern\n🎯 **Target:** PaymentService.confirm\n⚠️ **Issue:** Idempotency may fail\n🔎 **Evidence:** observed | duplicate callback accepted\n💥 **Impact:** duplicate billing\n🛠️ **Action:** verify duplicate callback';
const advise = id => ({ type: 'message', id, message: { role: 'assistant', content: [{ type: 'toolCall', id: `call-${id}`, name: 'advise', arguments: { severity: 'concern', note: NOTE } }] } });
function fixture(t) {
  const root = fs.mkdtempSync(path.join(os.tmpdir(), 'ar-batch-b-'));
  t.after(() => fs.rmSync(root, { recursive: true, force: true }));
  const id = 'WF_02';
  const dir = path.join(root, '.agents', 'orchestration', 'runtime');
  const evidenceDir = path.join(dir, `${id}-evidence`);
  fs.mkdirSync(evidenceDir, { recursive: true });
  const sessions = path.join(root, 'sessions');
  fs.mkdirSync(path.join(sessions, 'main'), { recursive: true });
  fs.writeFileSync(path.join(sessions, 'main.jsonl'), '{}\n');
  fs.writeFileSync(path.join(sessions, 'main', '__advisor.jsonl'), JSON.stringify(advise('n1')) + '\n');
  const ledger = newLedger(id);
  registerInventory(ledger, { sessions_root: sessions, expected_dispatch_ids: [], sessions: [{ session_id:'main_1',kind:'main',role:'main',session_file:'main.jsonl',advisor_state:'enabled' }] });
  collect(ledger);
  const reviewRef = `.agents/orchestration/runtime/${id}-evidence/review-report.json`;
  const proofRef = `.agents/orchestration/runtime/${id}-evidence/verification.json`;
  fs.writeFileSync(path.join(evidenceDir, 'review-report.json'), '{"accepted":true}\n');
  fs.writeFileSync(path.join(evidenceDir, 'verification.json'), '{"test":"passed"}\n');
  const runtime = { workflow_id:id, workflow_name:'wf_quick_update', status:'running', current_state:'CODE_REVIEW', artifacts:{ review_report:reviewRef, test_report:proofRef }, approval:{ status:'approved' }, testing:{ cycle:1 }, execution:{review_cycle:1}, metadata:{raw_context:{agent_outputs:[]}} };
  const runtimePath = path.join(dir, `${id}.json`);
  fs.writeFileSync(runtimePath, JSON.stringify(runtime));
  return {root,id,dir,evidenceDir,ledger,reviewRef,proofRef,runtime,runtimePath};
}

test('review checkpoint binds accepted artifact and refuses missing evidence', t => {
  const f=fixture(t);
  assert.equal(f.ledger.mode,'checkpoint','the only advisor ledger mode is checkpoint');
  assert.equal(markAcceptedReview(f.root,f.ledger,f.runtime).status,'review_checkpoint_recorded');
  assert.deepEqual(reviewCheckpointIssues(f.root,f.ledger,f.runtime),[]);
  assert.equal(f.ledger.checkpoint.review_cycle,1);
  assert.equal(f.ledger.checkpoint.source_attestation,'unverified');
  f.runtime.artifacts.review_report = '.agents/orchestration/runtime/WF_02-evidence/missing.json';
  assert.match(reviewCheckpointIssues(f.root,f.ledger,f.runtime).join(' '),/review_artifact_ref_changed/);
  assert.throws(()=>markAcceptedReview(f.root,f.ledger,f.runtime),/ENOENT/);
});
test('resolution evidence is hash-pinned and re-review needs revalidation',t=>{
  const f=fixture(t);markAcceptedReview(f.root,f.ledger,f.runtime);
  const id=f.ledger.concerns[0].id;
  const resolution={ concern_id:id, status:'resolved', reason:'Verified with current focused duplicate-callback test', evidence_refs:[{path:f.proofRef}] };
  assert.equal(applyConcernDisposition(f.root,f.ledger,resolution).status,'resolved');
  assert.deepEqual(unresolvedConcerns(f.ledger),[]);
  fs.writeFileSync(path.join(f.evidenceDir,'verification.json'),'{"test":"failed"}\n');
  assert.match(reviewCheckpointIssues(f.root,f.ledger,f.runtime).join(' '),/stale|resolution_evidence/);
  f.runtime.execution.review_cycle=2;
  assert.match(reviewCheckpointIssues(f.root,f.ledger,f.runtime).join(' '),/checkpoint_stale:review_cycle/);
  markAcceptedReview(f.root,f.ledger,f.runtime);
  assert.deepEqual(unresolvedConcerns(f.ledger).map(x=>x.id),[id]);
});
test('new note on previously fixed concern reopens it',t=>{
  const f=fixture(t);markAcceptedReview(f.root,f.ledger,f.runtime);
  const id=f.ledger.concerns[0].id;
  applyConcernDisposition(f.root,f.ledger,{concern_id:id,status:'resolved',reason:'Verification report proves the targeted fix',evidence_refs:[{path:f.proofRef}]});
  fs.appendFileSync(path.join(f.root,'sessions','main','__advisor.jsonl'),JSON.stringify(advise('n2'))+'\n');
  collect(f.ledger);
  assert.equal(f.ledger.concerns[0].status,'needs_evidence');
  assert.deepEqual(unresolvedConcerns(f.ledger).map(x=>x.id),[id]);
});
test('decision validation rejects fabricated evidence and unapproved deferral',t=>{
  const f=fixture(t); markAcceptedReview(f.root,f.ledger,f.runtime);
  const concern_id=f.ledger.concerns[0].id;
  assert.throws(()=>applyConcernDisposition(f.root,f.ledger,{concern_id,status:'resolved',reason:'Current evidence is sufficient',evidence_refs:[{path:'../../etc/passwd'}]}),/workflow-local/);
  assert.throws(()=>applyConcernDisposition(f.root,f.ledger,{concern_id,status:'deferred',reason:'Cannot resolve within approved scope',evidence_refs:[{path:f.proofRef}]}),/approval evidence/);
  assert.throws(()=>applyConcernDisposition(f.root,f.ledger,{concern_id,status:'informational',reason:'A material concern cannot be a nit'}),/only nit/);
});
test('sync-dispatches accepts checked result contract hints without attesting ancestry',t=>{
  const f=fixture(t); const resultsDir=path.join(f.evidenceDir,'results');fs.mkdirSync(resultsDir);
  const refName=(s)=>`.agents/orchestration/runtime/${f.id}-evidence/results/${s}`;
  fs.writeFileSync(path.join(resultsDir,'a.result.json'),JSON.stringify({dispatch_id:'impl_a',workflow_id:f.id}));
  fs.writeFileSync(path.join(resultsDir,'a.acceptance.json'),JSON.stringify({schema:{outcome:'valid'},dispatch_boundary:{outcome:'verified'}}));
  f.runtime.metadata.raw_context.agent_outputs=[{result_contract:'result-contract/v1',dispatch_id:'impl_a',result_ref:refName('a.result.json'),acceptance_ref:refName('a.acceptance.json')}];
  const synced=syncAcceptedDispatchHints(f.root,f.ledger,f.runtime);
  assert.equal(synced.new_dispatches,1);
  assert.equal(synced.exhaustive,false);
  assert.equal(f.ledger.inventory.attestation,'unverified');
  assert.deepEqual(f.ledger.inventory.expected_dispatch_ids,['impl_a']);
  collect(f.ledger);
  assert.match(f.ledger.scan.issues.join(' '),/missing_dispatch:impl_a/);
});
test('replayed accepted reviews and decisions remain deterministic',t=>{
  const f=fixture(t);
  const r1=markAcceptedReview(f.root,f.ledger,f.runtime);const r2=markAcceptedReview(f.root,f.ledger,f.runtime);
  assert.equal(r1.changed,true);assert.equal(r2.changed,false);
  const id=f.ledger.concerns[0].id;
  applyConcernDisposition(f.root,f.ledger,{concern_id:id,status:'resolved',reason:'Verification report proves the corrected behavior',evidence_refs:[{path:f.proofRef}]});
  saveLedger(f.root,f.ledger);
  const reloaded=loadLedger(f.root,f.id);
  assert.deepEqual(unresolvedConcerns(reloaded),[]);
  assert.deepEqual(reviewCheckpointIssues(f.root,reloaded,f.runtime),[]);
});
test('CLI exposes review/check/decide; never certifies clean completion',t=>{
  const f=fixture(t);saveLedger(f.root,f.ledger);
  const args=['--root',f.root,'--workflow-id',f.id];
  const review=run(['review',...args]);
  assert.equal(review.status,'reconciled');
  assert.notEqual(review.mode,'observe','a workflow without enrollment must not report the retired observe mode');
  const check=run(['check',...args]);
  assert.equal(check.status,'incomplete');
  assert.notEqual(check.mode,'observe','a workflow without enrollment must not report the retired observe mode');
  assert(check.problems.includes('session_lineage_unverified'));
  const decisionPath=path.join(f.root,'decision.json');
  fs.writeFileSync(decisionPath,JSON.stringify({concern_id:f.ledger.concerns[0].id,status:'resolved',reason:'Test report independently verifies fix',evidence_refs:[{path:f.proofRef}]}));
  assert.equal(run(['decide',...args,'--decision',decisionPath]).status,'resolved');
  assert.deepEqual(run(['check',...args]).outstanding,[]);
});

test('stale writer cannot silently overwrite concurrent collector changes',t=>{
  const f=fixture(t); saveLedger(f.root,f.ledger);
  const a=loadLedger(f.root,f.id), b=loadLedger(f.root,f.id);
  a.scan.issues=['writer_a']; saveLedger(f.root,a);
  b.scan.issues=['writer_b'];
  assert.throws(()=>saveLedger(f.root,b),/concurrent_ledger_update/);
  assert.deepEqual(loadLedger(f.root,f.id).scan.issues,['writer_a']);
});
test('decision evidence fingerprint mismatches are rejected',t=>{
  const f=fixture(t); markAcceptedReview(f.root,f.ledger,f.runtime);
  assert.throws(()=>applyConcernDisposition(f.root,f.ledger,{
    concern_id:f.ledger.concerns[0].id,status:'resolved',reason:'Verified from trusted current test output',
    evidence_refs:[{path:f.proofRef,sha256:'0'.repeat(64)}]
  }),/sha256 mismatch/);
});
