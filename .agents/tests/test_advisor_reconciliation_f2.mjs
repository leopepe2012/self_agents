import assert from 'node:assert/strict';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { test } from 'node:test';
import advisorReconciliationGate from '../../.omp/extensions/advisor-reconciliation-gate.mjs';
import {
  collect, findBoundChildLedger, loadLedger, nativeDispatchId, newLedger,
  registerInventory, saveLedger, syncAcceptedDispatchHints
} from '../scripts/advisor-reconciliation-core.mjs';
import { transcriptDriftIssues } from '../scripts/advisor-reconciliation-enforcement.mjs';

function setup(t, workflowId='F2_NATIVE') {
  const root = fs.mkdtempSync(path.join(os.tmpdir(), 'advisor-f2-'));
  t.after(() => fs.rmSync(root, { recursive: true, force: true }));
  const sessionDir = path.join(root, 'main-sessions');
  fs.mkdirSync(sessionDir);
  const mainFile = path.join(sessionDir, 'main.jsonl');
  fs.writeFileSync(mainFile, '{"type":"session"}\n');
  fs.mkdirSync(path.join(sessionDir, 'main'));
  fs.writeFileSync(path.join(sessionDir, 'main', '__advisor.jsonl'), '{"type":"session"}\n');
  const runtimeDir = path.join(root, '.agents', 'orchestration', 'runtime');
  const evidenceDir = path.join(runtimeDir, workflowId+'-evidence');
  const artifactDir = path.join(evidenceDir, 'omp-subagents');
  fs.mkdirSync(artifactDir, { recursive:true });
  const runtime = {
    workflow_id: workflowId, workflow_name:'wf_quick_update', status:'running',
    // F2 inventory/lifecycle mechanics are role-independent; review dispatch is admitted without a writer claim.
    current_state:'CODE_REVIEW',
    execution: { review_cycle:0, advisor_reconciliation:{
      mode:'checkpoint',
      ledger_ref: `.agents/orchestration/runtime/${workflowId}-evidence/advisor-concerns.json`
    }},
    metadata:{raw_context:{agent_outputs:[]}}
  };
  const runtimeFile = path.join(runtimeDir, workflowId+'.json');
  fs.writeFileSync(runtimeFile, JSON.stringify(runtime));
  function hooks() {
    const handlers = new Map(), bus = new Map();
    advisorReconciliationGate({
      on:(event,callback)=>handlers.set(event,callback),
      events:{on:(event,callback)=>bus.set(event,callback)}
    });
    return {handlers,bus};
  }
  const main = hooks();
  const ctx = {cwd:root,agent:{kind:'main',id:'main'},sessionManager:{getSessionFile:()=>mainFile}};
  const initialLedger = newLedger(workflowId);
  registerInventory(initialLedger, { sessions_root: sessionDir, expected_dispatch_ids: [],
    sessions: [{ session_id: 'main1', kind: 'main', role: 'main', session_file: 'main.jsonl',
      advisor_state: 'enabled' }] });
  saveLedger(root, initialLedger);
  assert.equal(loadLedger(root,workflowId).inventory.sessions.length,1);
  const dispatch = (input,toolCallId='task-1', context=ctx, h=main.handlers) =>
    h.get('tool_call')({toolName:'task',toolCallId,input},context);
  const lifecycle = (status='completed', config={}, b=main.bus) =>
    b.get('task:subagent:lifecycle')({
      status,agent:'code_reviewer',id:'agent-1',index:0,parentToolCallId:'task-1',
      sessionFile:path.join(artifactDir,'agent-1.jsonl'),...config
    });
  const makeSession = (name, { advisor=true,note=null }={}) => {
    const file=path.join(artifactDir,name+'.jsonl');
    fs.writeFileSync(file,'{"type":"session"}\n');
    if(advisor){
      const dir=path.join(artifactDir,name);
      fs.mkdirSync(dir,{recursive:true});
      const lines=['{"type":"session"}'];
      if(note){
        lines.push(JSON.stringify({type:'message',id:'note-'+name,
          message:{role:'assistant',content:[{type:'toolCall',id:'call-'+name,name:'advise',
          arguments:{severity:'concern',note}}]}}));
      }
      fs.writeFileSync(path.join(dir,'__advisor.jsonl'),lines.join('\n')+'\n');
    }
    return file;
  };
  return {root,sessionDir,mainFile,evidenceDir,artifactDir,runtime,ctx,main,
    dispatch,lifecycle,makeSession,workflowId,hooks};
}

test('F2 flat native task creates an expected dispatch before child lifecycle',t=>{
  const f=setup(t);
  const input={agent:'code_reviewer',task:'review'};
  assert.equal(f.dispatch(input),undefined);
  const id=nativeDispatchId(f.workflowId,'task-1',0,'code_reviewer');
  const ledger=loadLedger(f.root,f.workflowId);
  assert.deepEqual(ledger.inventory.expected_dispatch_ids,[id]);
  assert.equal(ledger.inventory.sessions.length,1);
  collect(ledger);
  assert.ok(ledger.scan.issues.includes('missing_dispatch:'+id));
  assert.equal(ledger.concerns.length,0);
});

test('F2 child artifact outside main sessions_root is scanned only after correlated lifecycle',t=>{
  const f=setup(t);
  const note='**Target:** CheckoutService.pay\n**Issue:** duplicate side effect\n**Evidence:** repeated charge\n**Impact:** incorrect billing\n**Action:** add idempotency';
  const file=f.makeSession('agent-1',{note});
  f.dispatch({agent:'code_reviewer',task:'review'});
  f.lifecycle('started',{sessionFile:file});
  f.lifecycle('completed',{sessionFile:file});
  const ledger=loadLedger(f.root,f.workflowId);
  assert.equal(ledger.inventory.sessions.length,2);
  const child=ledger.inventory.sessions.find(x=>x.kind==='sub');
  assert.equal(child.source_root,fs.realpathSync(f.artifactDir));
  assert.equal(child.session_file,'agent-1.jsonl');
  assert.equal(child.advisor_state,'enabled');
  assert.equal(child.lifecycle_status,'completed');
  assert.equal(ledger.inventory.attestation,'unverified');
  assert.ok(!ledger.inventory.dispatch_index?.exhaustive);
  assert.equal(ledger.concerns.length,0,'lifecycle does not scan transcripts');
  collect(ledger);
  assert.equal(ledger.scan.issues.length,0,JSON.stringify(ledger.scan.issues));
  assert.equal(ledger.concerns.length,1);
  assert.equal(ledger.concerns[0].severity,'concern');
  assert.equal(transcriptDriftIssues(ledger).length,0);
});

test('F2 native batch tracks each index and report gaps for missing child completion',t=>{
  const f=setup(t);
  const task={context:'work',tasks:[{agent:'code_reviewer',task:'a'},{agent:'code_reviewer',task:'b'}]};
  assert.equal(f.dispatch(task,'batch-1'),undefined);
  const expected=[
    nativeDispatchId(f.workflowId,'batch-1',0,'code_reviewer'),
    nativeDispatchId(f.workflowId,'batch-1',1,'code_reviewer')
  ];
  assert.deepEqual(loadLedger(f.root,f.workflowId).inventory.expected_dispatch_ids,expected);
  f.makeSession('agent-a');
  f.lifecycle('completed',{parentToolCallId:'batch-1',id:'agent-a',agent:'code_reviewer',index:0,
    sessionFile:path.join(f.artifactDir,'agent-a.jsonl')});
  const ledger=loadLedger(f.root,f.workflowId);
  assert.equal(ledger.inventory.sessions.filter(x=>x.kind==='sub').length,1);
  collect(ledger);
  assert.ok(ledger.scan.issues.includes('missing_dispatch:'+expected[1]));
  assert.ok(!ledger.scan.issues.includes('missing_dispatch:'+expected[0]));
});

test('F2 lifecycle duplicate/start-after-complete does not rewrite evidence or regress status',t=>{
  const f=setup(t);
  const file=f.makeSession('agent-1');
  f.dispatch({agent:'code_reviewer',task:'review'});
  f.lifecycle('started',{sessionFile:file});
  f.lifecycle('completed',{sessionFile:file});
  const ledgerFile=path.join(f.evidenceDir,'advisor-concerns.json');
  const stable=fs.readFileSync(ledgerFile);
  f.lifecycle('completed',{sessionFile:file});
  f.lifecycle('started',{sessionFile:file});
  assert.deepEqual(fs.readFileSync(ledgerFile),stable);
  assert.equal(loadLedger(f.root,f.workflowId).inventory.sessions[1].lifecycle_status,'completed');
});

test('F2 terminal event with no session file remains a durable known gap',t=>{
  const f=setup(t);
  const owner=f.makeSession('agent-1');
  f.dispatch({agent:'code_reviewer',task:'review'});
  f.lifecycle('started',{sessionFile:owner});
  const subCtx={cwd:f.root,agent:{kind:'sub',id:'agent-1',name:'code_reviewer',parentId:'main'},
    sessionManager:{getSessionFile:()=>owner}};
  const nested=f.hooks();
  assert.equal(nested.handlers.get('tool_call')({
    toolName:'task',toolCallId:'nested-call',input:{agent:'tester',task:'nested'}
  },subCtx),undefined);
  const before=loadLedger(f.root,f.workflowId);
  const sessions=JSON.parse(JSON.stringify(before.inventory.sessions));
  nested.bus.get('task:subagent:lifecycle')({
    status:'completed',agent:'tester',id:'grandchild-1',index:0,
    parentToolCallId:'nested-call',sessionFile:undefined
  });
  const nestedId=nativeDispatchId(f.workflowId,'nested-call',0,'tester');
  const gap=`native_source_unavailable:${nestedId}:native_session_file_unknown`;
  const ledger=loadLedger(f.root,f.workflowId);
  assert.deepEqual(ledger.inventory.sessions,sessions,'absent session file must not forge a child session');
  assert.deepEqual(ledger.inventory.native_gaps,[gap]);
  collect(ledger);
  assert.ok(ledger.scan.issues.includes(gap));
  assert.ok(ledger.scan.issues.includes('missing_dispatch:'+nestedId));
});

test('F2 reviewer terminal lifecycle without session file persists native gap and no reviewer identity',t=>{
  const f=setup(t);
  const id=nativeDispatchId(f.workflowId,'task-1',0,'code_reviewer');
  assert.equal(f.dispatch({agent:'code_reviewer',task:'review'}),undefined);
  const before=loadLedger(f.root,f.workflowId);
  const sessions=JSON.parse(JSON.stringify(before.inventory.sessions));
  f.lifecycle('completed',{sessionFile:undefined});
  const ledger=loadLedger(f.root,f.workflowId);
  assert.deepEqual(ledger.inventory.sessions,sessions,'absent session file must not forge a child session');
  assert.deepEqual(ledger.inventory.native_gaps,[`native_source_unavailable:${id}:native_session_file_unknown`]);
  assert.equal(ledger.pending_review,undefined,'absent session file must not fabricate a reviewer identity');
});

test('F2 unobserved or wrong-role child cannot forge a registered session',t=>{
  const f=setup(t);
  f.makeSession('agent-1');
  f.lifecycle('completed');
  assert.equal(loadLedger(f.root,f.workflowId).inventory.sessions.length,1);
  f.dispatch({agent:'code_reviewer',task:'review'});
  f.lifecycle('completed',{agent:'tester'});
  const ledger=loadLedger(f.root,f.workflowId);
  assert.equal(ledger.inventory.sessions.length,1);
  collect(ledger);
  assert.ok(ledger.scan.issues.some(x=>x.startsWith('missing_dispatch:')));
});

test('F2 nested child task can be mapped using its registered native agent id and session',t=>{
  const f=setup(t);
  const owner=f.makeSession('agent-1');
  f.dispatch({agent:'code_reviewer',task:'review'});
  f.lifecycle('started',{sessionFile:owner});
  const subCtx={cwd:f.root,agent:{kind:'sub',id:'agent-1',name:'code_reviewer',parentId:'main'},
    sessionManager:{getSessionFile:()=>owner}};
  assert.equal(findBoundChildLedger(f.root,'agent-1',owner)?.workflow_id,f.workflowId);
  const nested=f.hooks();
  const nestedInput={agent:'tester',task:'nested'};
  const started=nested.handlers.get('tool_call')({
    toolName:'task',toolCallId:'nested-call',input:nestedInput
  },subCtx);
  assert.equal(started,undefined);
  const grandchild=f.makeSession('grandchild-1');
  nested.bus.get('task:subagent:lifecycle')({
    status:'completed',agent:'tester',id:'grandchild-1',
    parentToolCallId:'nested-call',index:0,sessionFile:grandchild
  });
  f.lifecycle('completed',{sessionFile:owner});
  const ledger=loadLedger(f.root,f.workflowId);
  const children=ledger.inventory.sessions.filter(x=>x.kind==='sub');
  assert.equal(children.length,2);
  assert.ok(children.some(x=>x.role==='tester'));
  collect(ledger);
  assert.deepEqual(ledger.scan.issues,[]);
});

test('F2 nested caller with incorrect native id or session cannot register a child',t=>{
  const f=setup(t);
  const owner=f.makeSession('agent-1');
  f.dispatch({agent:'code_reviewer',task:'review'});
  f.lifecycle('started',{sessionFile:owner});
  const nested=f.hooks();
  const wrongCtx={cwd:f.root,agent:{kind:'sub',id:'other-agent'},
    sessionManager:{getSessionFile:()=>owner}};
  assert.equal(nested.handlers.get('tool_call')({
    toolName:'task',toolCallId:'unexpected',input:{agent:'tester',task:'nested'}
  },wrongCtx),undefined);
  const ledger=loadLedger(f.root,f.workflowId);
  assert.equal(ledger.inventory.expected_dispatch_ids.length,1);
});

test('F2 same native session reused for multiple dispatches is scanned once',t=>{
  const f=setup(t);
  const owner=f.makeSession('agent-1');
  f.dispatch({agent:'code_reviewer',task:'one'},'task-1');
  f.lifecycle('completed',{sessionFile:owner,parentToolCallId:'task-1'});
  f.dispatch({agent:'code_reviewer',task:'two'},'task-2');
  f.lifecycle('completed',{sessionFile:owner,parentToolCallId:'task-2'});
  const ledger=loadLedger(f.root,f.workflowId);
  const child=ledger.inventory.sessions.find(x=>x.kind==='sub');
  assert.equal(ledger.inventory.sessions.length,2);
  assert.equal(child.dispatch_ids.length,2);
  collect(ledger);
  assert.deepEqual(ledger.scan.issues,[]);
  assert.equal(transcriptDriftIssues(ledger).length,0);
});

test('F2 rejects same agent id with another session file rather than silently rebinding',t=>{
  const f=setup(t);
  const one=f.makeSession('agent-1');
  const other=f.makeSession('agent-2');
  f.dispatch({agent:'code_reviewer',task:'one'},'task-1');
  f.lifecycle('completed',{sessionFile:one});
  f.dispatch({agent:'code_reviewer',task:'two'},'task-2');
  f.lifecycle('completed',{sessionFile:other,parentToolCallId:'task-2'});
  const ledger=loadLedger(f.root,f.workflowId);
  assert.ok(ledger.inventory.native_gaps.some(x=>x.startsWith('native_agent_session_conflict:')));
  collect(ledger);
  assert.ok(ledger.scan.issues.some(x=>x.startsWith('native_agent_session_conflict:')));
});

test('F2 result-contract hint sync preserves native expected IDs and cannot claim exhaustive coverage',t=>{
  const f=setup(t);
  f.dispatch({agent:'code_reviewer',task:'review'});
  const ledger=loadLedger(f.root,f.workflowId);
  const expected=[...ledger.inventory.expected_dispatch_ids];
  const result=syncAcceptedDispatchHints(f.root,ledger,f.runtime);
  assert.equal(result.exhaustive,false);
  assert.deepEqual(ledger.inventory.expected_dispatch_ids,expected);
  assert.equal(ledger.inventory.dispatch_index.exhaustive,false);
});

test('S provisional protected index does not create accepted advisor hint',t=>{
  const f=setup(t);
  const ledger=loadLedger(f.root,f.workflowId);
  f.runtime.metadata.raw_context.agent_outputs.push({result_contract:'result-contract/v1',
    dispatch_id:'provisional',candidate:{ref:'not-yet-committed',sha256:'a'.repeat(64)}});
  const result=syncAcceptedDispatchHints(f.root,ledger,f.runtime);
  assert.equal(result.new_dispatches,0);
  assert.deepEqual(result.gaps,[]);
  assert.ok(!ledger.inventory.expected_dispatch_ids.includes('provisional'));
});

test('F2 DIRECT and observe workflows do not acquire native child inventory',t=>{
  const f=setup(t);
  const unrelated=f.hooks();
  const ctx={cwd:f.root,agent:{kind:'main'},sessionManager:{getSessionFile:()=>path.join(f.sessionDir,'unrelated.jsonl')}};
  unrelated.handlers.get('tool_call')({
    toolName:'task',toolCallId:'DIRECT',input:{agent:'implementer',task:'x'}
  },ctx);
  const ledger=loadLedger(f.root,f.workflowId);
  assert.equal(ledger.inventory.expected_dispatch_ids.length,0);
});

test('F2 async lifecycle delivered after task tool_result remains correlated',t=>{
  const f=setup(t);
  const child=f.makeSession('agent-1');
  f.dispatch({agent:'code_reviewer',task:'detached async review'},'async-tool');
  // The sessionless gate registers no tool_result hook; invoke it only if a future adapter provides one.
  f.main.handlers.get('tool_result')?.({
    toolName:'task',toolCallId:'async-tool',isError:false,input:{agent:'code_reviewer'}
  },f.ctx);
  f.lifecycle('started',{parentToolCallId:'async-tool',sessionFile:child,detached:true});
  f.lifecycle('completed',{parentToolCallId:'async-tool',sessionFile:child,detached:true});
  const ledger=loadLedger(f.root,f.workflowId);
  assert.equal(ledger.inventory.sessions.length,2);
  assert.equal(ledger.inventory.sessions[1].lifecycle_status,'completed');
  collect(ledger);
  assert.deepEqual(ledger.scan.issues,[]);
});

test('F2 terminal lifecycle with a named but missing source file records known gap',t=>{
  const f=setup(t);
  f.dispatch({agent:'code_reviewer',task:'review'});
  f.lifecycle('completed',{sessionFile:path.join(f.artifactDir,'not-written.jsonl')});
  const ledger=loadLedger(f.root,f.workflowId);
  assert.equal(ledger.inventory.sessions.length,1);
  assert.ok(ledger.inventory.native_gaps.some(x=>x.includes('native_session_file_missing')));
  collect(ledger);
  assert.ok(ledger.scan.issues.some(x=>x.includes('native_session_file_missing')));
});

test('F2 absent advisor transcript remains unknown rather than false disabled',t=>{
  const f=setup(t);
  const child=f.makeSession('agent-1',{advisor:false});
  f.dispatch({agent:'code_reviewer',task:'review'});
  f.lifecycle('completed',{sessionFile:child});
  const ledger=loadLedger(f.root,f.workflowId);
  assert.equal(ledger.inventory.sessions[1].advisor_state,'unknown');
  collect(ledger);
  assert.ok(ledger.scan.issues.some(x=>x.startsWith('advisor_state_unknown:')));
});
