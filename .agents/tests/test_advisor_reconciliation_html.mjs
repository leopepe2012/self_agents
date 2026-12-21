import assert from 'node:assert/strict';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { createHash } from 'node:crypto';
import { test } from 'node:test';
import { Script } from 'node:vm';
import { newLedger, saveLedger, ledgerPath } from '../scripts/advisor-reconciliation-core.mjs';
import { buildAdvisorReportSnapshot, escapeAdvisorReportJson, renderAdvisorHtmlReport,
  renderAdvisorReconciliationReport, writeAdvisorReconciliationHtmlReport } from '../scripts/advisor-reconciliation-report.mjs';

const template = new URL('../templates/advisor-reconciliation-report.html', import.meta.url);
const digest = bytes => createHash('sha256').update(bytes).digest('hex');
function runtime(id) {
  return { workflow_id:id, workflow_name:'wf_quick_update',
    current_state:'CODE_REVIEW', execution:{review_cycle:1,
      advisor_reconciliation:{mode:'checkpoint'}} };
}
function sample(id='HTML_SAMPLE') {
  const ledger=newLedger(id);
  ledger.checkpoint={
    review_sha256:'a'.repeat(64), review_state:'CODE_REVIEW', review_cycle:1,
    collection:{status:'incomplete',sessions_scanned:0,known_gaps:['missing_dispatch:child1']}
  };
  ledger.concerns.push({
    id:'AC-MALICIOUS',severity:'blocker',fingerprint:'f'.repeat(64),
    note:'</script><script>alert("pwned")</script> & \u2028 \u2029',
    target:'<svg onload=alert(1)>',issue:'A | B',impact:'duplicate',
    action:'verify',status:'open',resolution:null,
    source_refs:[{record_key:'main1/__advisor.jsonl:record',delivery:'unknown'}]
  });
  return ledger;
}
function extract(html) {
  const match=html.match(/<script type="application\/json" id="advisor-report-data">([\s\S]*?)<\/script>/);
  assert.ok(match,'embedded JSON data tag must exist');
  return JSON.parse(match[1]);
}

test('snapshot is deterministic, strict and only allows presentation-safe fields',()=>{
  const ledger=sample();
  const state=runtime(ledger.workflow_id);
  state.metadata={private_secret:'never embed',raw_context:{credentials:'danger'}};
  ledger.inventory.secret='never embed either';
  const options={generated_at:'2026-11-21T00:00:00.000Z',ledger_sha256:'f'.repeat(64)};
  const a=buildAdvisorReportSnapshot(ledger,state,options);
  const b=buildAdvisorReportSnapshot(ledger,state,options);
  assert.deepEqual(a,b);
  assert.equal(a.schema,'advisor-reconciliation-report/v1');
  assert.equal(a.source.coverage_certified,false);
  assert.equal(a.checkpoint.authorization,'not_evaluated_in_report');
  assert.equal(a.summary.outstanding_material,1);
  assert.equal(a.concerns[0].display_status,'UNRESOLVED');
  assert.equal(a.concerns[0].sources[0].record_key,'main1/__advisor.jsonl:record');
  assert.equal(a.concerns[0].sources[0].local_href,undefined);
  assert.doesNotMatch(JSON.stringify(a),/never embed|danger|credentials/);
  assert.throws(()=>buildAdvisorReportSnapshot(ledger,null,options),/invalid_report_runtime/);
  assert.throws(()=>buildAdvisorReportSnapshot({},state,options),/invalid_report_ledger/);
});

test('valid zero notes with incomplete inventory never claim coverage or receipt',()=>{
  const ledger=sample();
  ledger.concerns=[];
  const data=buildAdvisorReportSnapshot(ledger,runtime(ledger.workflow_id));
  assert.equal(data.summary.total,0);
  assert.equal(data.collection.status,'incomplete');
  assert.deepEqual(data.collection.known_gaps,['missing_dispatch:child1']);
  assert.equal(data.checkpoint.receipt_recorded,false);
  assert.equal(data.source.coverage_certified,false);
});

test('valid zero notes without advisor enrollment never present a retired observe or enforce mode',()=>{
  const ledger=sample();
  ledger.concerns=[];
  const enrolled=buildAdvisorReportSnapshot(ledger,runtime(ledger.workflow_id));
  assert.equal(enrolled.workflow.mode,'checkpoint');
  const bare=runtime(ledger.workflow_id);
  delete bare.execution.advisor_reconciliation;
  const data=buildAdvisorReportSnapshot(ledger,bare);
  assert.equal(['observe','enforce'].includes(data.workflow.mode),false,
    'an unenrolled workflow must not be labelled with a retired advisor mode: '+data.workflow.mode);
  assert.equal(data.summary.total,0);
  assert.equal(data.source.coverage_certified,false);
  assert.equal(data.checkpoint.receipt_recorded,false);
  assert.doesNotMatch(renderAdvisorReconciliationReport(ledger,bare),/- Mode: `(observe|enforce)`/);
});

test('script boundaries, SVG, hostile attributes and Unicode separators are escaped',()=>{
  const data=buildAdvisorReportSnapshot(sample(),runtime('HTML_SAMPLE'));
  const escaped=escapeAdvisorReportJson(data);
  assert.doesNotMatch(escaped,/<script|<\/script|<svg|[\u2028\u2029]/);
  assert.match(escaped,/\\u003c/);
  assert.match(escaped,/\\u2028/);
  const html=renderAdvisorHtmlReport(fs.readFileSync(template,'utf8'),data);
  assert.equal(extract(html).concerns[0].note,data.concerns[0].note);
  assert.equal(html.split('id="advisor-report-data"').length,2);
  assert.throws(()=>renderAdvisorHtmlReport('missing',data),/template_placeholder/);
  assert.throws(()=>renderAdvisorHtmlReport('x __ADVISOR_REPORT_JSON_SNAPSHOT__ y __ADVISOR_REPORT_JSON_SNAPSHOT__',data),
    /template_placeholder/);
  assert.throws(()=>renderAdvisorHtmlReport('__ADVISOR_REPORT_JSON_SNAPSHOT__',{schema:'other'}),
    /unsupported_report_schema/);
});

test('template is standalone, read-only and does not load remote resources',()=>{
  const templateText=fs.readFileSync(template,'utf8');
  assert.equal(templateText.split('__ADVISOR_REPORT_JSON_SNAPSHOT__').length,2);
  assert.doesNotMatch(templateText,/<script[^>]*src=|<link[^>]*href=|fetch\(|XMLHttpRequest|https?:\/\//i);
  assert.match(templateText,/textContent/);
  assert.match(templateText,/file\.slice\(0,MAX_RAW\)\.text\(\)/);
  assert.match(templateText,/PAGE_SIZE=20/);
  assert.doesNotMatch(templateText,/\.innerHTML\s*=/);
});

test('writer embeds persisted ledger SHA and leaves no temp or lock residue',t=>{
  const root=fs.mkdtempSync(path.join(os.tmpdir(),'advisor-html-'));
  t.after(()=>fs.rmSync(root,{recursive:true,force:true}));
  const ledger=sample();
  saveLedger(root,ledger);
  const dir=path.dirname(ledgerPath(root,ledger.workflow_id));
  fs.writeFileSync(path.join(dir,'approval.json'),'{"approved":true}\n');
  const stateDir=path.dirname(dir);
  fs.writeFileSync(path.join(stateDir,ledger.workflow_id+'.json'),JSON.stringify(runtime(ledger.workflow_id)));
  const result=writeAdvisorReconciliationHtmlReport(root,ledger.workflow_id);
  assert.equal(result.report_status,'written');
  const html=fs.readFileSync(path.join(root,result.report_ref),'utf8');
  const snapshot=extract(html);
  assert.equal(snapshot.source.ledger_sha256,digest(fs.readFileSync(ledgerPath(root,ledger.workflow_id))));
  assert.equal(snapshot.concerns[0].material_outstanding,true);
  assert.equal(snapshot.concerns[0].sources[0].local_href,undefined,'record_key is never converted to a path');
  assert.deepEqual(fs.readdirSync(dir).filter(f=>f.includes('advisor-reconciliation-report.html.')),[]);
  assert.throws(()=>writeAdvisorReconciliationHtmlReport(root,'../BAD'),/invalid workflow_id/);
});

test('links are only emitted for top-level regular evidence in this workflow',t=>{
  const root=fs.mkdtempSync(path.join(os.tmpdir(),'advisor-html-ref-'));
  t.after(()=>fs.rmSync(root,{recursive:true,force:true}));
  const ledger=sample();
  const id=ledger.workflow_id;
  ledger.concerns[0].status='suppressed';
  ledger.concerns[0].resolution={review_sha256:ledger.checkpoint.review_sha256,
    needs_revalidation:false,reason:'Approved release exception',owner:'reviewer',
    approval_ref:'.agents/orchestration/runtime/'+id+'-evidence/approval.json',
    evidence_refs:[
      {path:'.agents/orchestration/runtime/'+id+'-evidence/approval.json',sha256:digest('{}')},
      {path:'.agents/orchestration/runtime/'+id+'-evidence/nested/unsafe.json',sha256:'c'.repeat(64)}
    ]};
  saveLedger(root,ledger);
  const dir=path.dirname(ledgerPath(root,id));
  fs.writeFileSync(path.join(dir,'approval.json'),'{}');
  fs.writeFileSync(path.join(path.dirname(dir),id+'.json'),JSON.stringify(runtime(id)));
  const result=writeAdvisorReconciliationHtmlReport(root,id);
  const evidence=extract(fs.readFileSync(path.join(root,result.report_ref),'utf8')).concerns[0].resolution.evidence_refs;
  assert.equal(evidence[0].local_href,'approval.json');
  assert.equal(evidence[1].local_href,undefined);
});


test('embedded browser script parses as JavaScript without a server',()=>{
  const html=fs.readFileSync(template,'utf8');
  const matches=[...html.matchAll(/<script>([\s\S]*?)<\/script>/g)];
  assert.equal(matches.length,1,'exactly one executable inline script expected');
  assert.doesNotThrow(()=>new Script(matches[0][1],{
    filename:'advisor-reconciliation-report.inline.js'
  }));
});
