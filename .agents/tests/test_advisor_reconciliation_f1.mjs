import assert from 'node:assert/strict';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import crypto from 'node:crypto';
import { test } from 'node:test';
import advisorReconciliationGate from '../../.omp/extensions/advisor-reconciliation-gate.mjs';
import { findBoundLedger, loadLedger } from '../scripts/advisor-reconciliation-core.mjs';
import { sessionIdentity, sessionInventory } from '../scripts/advisor-session.mjs';
import { execFileSync } from 'node:child_process';
import { fileURLToPath } from 'node:url';

const REPO = fileURLToPath(new URL('../../', import.meta.url));

function takeoverFixture(t) {
  const f = setup(t, {mode:'observe', workflowId:'wf-demo-1', withAdvisor:false});
  const source = `
import sys, shutil, json, hashlib, os, unittest
from pathlib import Path
sys.path.insert(0, str(Path(sys.argv[1])/".agents/tests"))
from test_knowledge_operator_recovery import BoundWorkflow, SCRIPTS, canonical_bytes
w=BoundWorkflow(unittest.TestCase())
target=Path(sys.argv[2])
shutil.copytree(w.root,target,dirs_exist_ok=True)
shutil.copytree(SCRIPTS,target/".agents/scripts",ignore=shutil.ignore_patterns("__pycache__"))
binding=target/".agents/orchestration/runtime/.knowledge-core-session-binding.json"
value=json.loads(binding.read_bytes())
value["workspace"]=str(target.resolve())
value["session_sha256"]=hashlib.sha256(os.path.realpath(sys.argv[3]).encode()).hexdigest()
binding.write_bytes(canonical_bytes(value))
`;
  execFileSync('python', ['-c',source,REPO,f.root,f.mainFile], {cwd:REPO,encoding:'utf8'});
  const nextFile=path.join(f.sessions,'next-main.jsonl');
  fs.writeFileSync(nextFile,'{}\n');
  const prompts=[];
  const next={...f.context,hasUI:true,sessionManager:{getSessionFile:()=>nextFile},
    ui:{confirm:async (...args)=>{prompts.push(args);return true;}}};
  const tool=f.registered.find(tool=>tool.name==='knowledge_core_bind');
  const call=(ctx=next,signal)=>tool.execute('takeover',{workflow_id:f.workflowId},signal,()=>{},ctx);
  const inventory=()=>{
    const files={};
    const visit=dir=>{for(const name of fs.readdirSync(dir)) {
      if(name==='.git') continue;
      const absolute=path.join(dir,name),stat=fs.statSync(absolute);
      if(stat.isDirectory()) visit(absolute);
      else files[path.relative(f.root,absolute)]=fs.readFileSync(absolute).toString('base64');
    }};
    visit(f.root);
    return files;
  };
  return {...f,next,nextFile,prompts,tool,call,inventory};
}

function setup(t, { mode = 'checkpoint', workflowId = 'F1_WF', withAdvisor = true } = {}) {
  const root = fs.mkdtempSync(path.join(os.tmpdir(), 'advisor-f1-'));
  t.after(() => fs.rmSync(root, { recursive: true, force: true }));
  const sessions = path.join(root, 'omp-sessions');
  fs.mkdirSync(sessions, { recursive: true });
  const mainFile = path.join(sessions, 'main.jsonl');
  fs.writeFileSync(mainFile, '{"type":"session"}\n');
  if (withAdvisor) {
    fs.mkdirSync(path.join(sessions, 'main'), { recursive: true });
    fs.writeFileSync(path.join(sessions, 'main', '__advisor.jsonl'), '{"type":"session"}\n');
  }
  const runtimeDir = path.join(root, '.agents', 'orchestration', 'runtime');
  fs.mkdirSync(runtimeDir, { recursive: true });
  const ledgerRef = `.agents/orchestration/runtime/${workflowId}-evidence/advisor-concerns.json`;
  const runtimeFile = path.join(runtimeDir, `${workflowId}.json`);
  const runtime = {
    workflow_id: workflowId, workflow_name: 'wf_quick_update',
    current_state: 'CODE_REVIEW', status: 'running',
    execution: { review_cycle: 0, advisor_reconciliation: { mode, ledger_ref: ledgerRef } }
  };
  const saveRuntime = () => fs.writeFileSync(runtimeFile, JSON.stringify(runtime));
  saveRuntime(); // Simulates external Bash/Python/MCP persistence: no OMP write event.
  const handlers = new Map(), bus = new Map(), registered = [];
  const zod = {
    object: shape => ({ shape }),
    string: () => ({ regex: pattern => ({ pattern }) })
  };
  advisorReconciliationGate({
    zod,
    on: (name, callback) => handlers.set(name, callback),
    events: { on: (name, callback) => bus.set(name, callback) },
    registerTool: def => registered.push(def)
  });
  const context = { cwd: root, agent: { kind: 'main' }, sessionManager: { getSessionFile: () => mainFile } };
  const bind = (id = workflowId, ctx = context, signal) =>
    registered.find(tool => tool.name === 'advisor_checkpoint_bind')
      .execute('bind-call', { workflow_id: id }, signal, () => {}, ctx);
  const ledgerFile = path.join(root, ledgerRef);
  return { root, sessions, mainFile, runtime, runtimeFile, saveRuntime, workflowId, ledgerRef,
    registered, handlers, bus, context, bind, ledgerFile };
}

test('held checkpoint session can be detached without deleting its evidence', async t => {
  const f = setup(t);
  assert.equal((await f.bind()).details.status, 'bound');
  const before = fs.readFileSync(f.ledgerFile);
  const detach = f.registered.find(tool => tool.name === 'workflow_session_detach');
  assert.ok(detach, 'workflow_session_detach must be registered');
  const result = await detach.execute('detach-call', {workflow_id: f.workflowId}, undefined, () => {}, f.context);
  assert.notEqual(result.isError, true);
  assert.deepEqual(fs.readFileSync(f.ledgerFile), before);
});

test('Windows case alias preserves advisor detach selection across reopen', async t => {
  if (process.platform !== 'win32') return t.skip('Windows case-insensitive path required');
  const f = setup(t);
  const alias = { ...f.context, cwd: f.root.toUpperCase(),
    sessionManager: { getSessionFile: () => f.mainFile.toUpperCase() } };
  assert.equal((await f.bind()).details.status, 'bound');
  assert.equal(findBoundLedger(alias.cwd, alias.sessionManager.getSessionFile(), {active:true}).workflow_id, f.workflowId);
  const identity = sessionIdentity(f.root, f.mainFile);
  assert.equal(sessionInventory(alias.cwd, {session_sha256:identity.session_sha256}).selection.workflow_id, f.workflowId);
  const detach = f.registered.find(tool => tool.name === 'workflow_session_detach');
  const result = await detach.execute('detach-alias', {workflow_id: f.workflowId}, undefined, () => {}, alias);
  assert.notEqual(result.isError, true, JSON.stringify(result));
  assert.equal(findBoundLedger(f.root, f.mainFile, {active:true}), null);
  assert.equal(findBoundLedger(f.root, f.mainFile).workflow_id, f.workflowId);
  const handlers = new Map(), bus = new Map(), tools = [];
  const zod = {object: shape => ({shape}), string: () => ({regex: pattern => ({pattern})})};
  advisorReconciliationGate({zod, on:(name, fn)=>handlers.set(name, fn),
    events:{on:(name, fn)=>bus.set(name, fn)}, registerTool: tool=>tools.push(tool)});
  const bind = tools.find(tool=>tool.name==='advisor_checkpoint_bind');
  const rebound = await bind.execute('rebind', {workflow_id:f.workflowId}, undefined, ()=>{}, alias);
  assert.equal(rebound.details?.status, 'bound', JSON.stringify(rebound));
  const child = path.join(f.sessions, 'reviewer.jsonl');
  fs.writeFileSync(child, '{}\n');
  assert.equal(handlers.get('tool_call')({toolName:'task', toolCallId:'reopened-review',
    input:{agent:'code_reviewer', task:'review'}}, alias), undefined);
  bus.get('task:subagent:lifecycle')({agent:'code_reviewer', status:'completed', id:'reopened-child',
    parentToolCallId:'reopened-review', index:0, sessionFile:child});
  assert.equal(loadLedger(f.root, f.workflowId).pending_review.state, 'pending');
});

test('F1 preserves its essential role-bound bootstrap alongside native and core knowledge tools', t => {
  const f = setup(t);
  const tools = new Map(f.registered.map(tool => [tool.name, tool]));
  assert.equal(f.registered.length, 5);
  assert.deepEqual([...tools.keys()].sort(), [
    'advisor_checkpoint_bind', 'knowledge_core_bind', 'knowledge_core_release', 'knowledge_dispatch_arm', 'workflow_session_detach'
  ]);
  const native = tools.get('knowledge_dispatch_arm');
  assert.deepEqual(Object.keys(native.parameters.shape), ['workflow_id', 'dispatch_id', 'role']);
  for (const name of ['advisor_checkpoint_bind', 'knowledge_core_bind', 'knowledge_core_release']) {
    const tool = tools.get(name);
    assert.equal(tool.loadMode, 'essential');
    assert.deepEqual(Object.keys(tool.parameters.shape), ['workflow_id']);
  }
  assert.equal(tools.get('knowledge_core_bind').approval, 'exec');
  assert.equal(fs.existsSync(f.ledgerFile), false, 'tool registration must be side-effect free');
  assert.equal(fs.existsSync(path.join(f.root, '.agents/orchestration/runtime/.knowledge-core-session-binding.json')), false);
});

test('bind_takeover: one affirmative host confirmation transfers ownership and reopens idempotently', async t => {
  const f=takeoverFixture(t), original=fs.readFileSync(path.join(f.root,'.agents/orchestration/runtime/.knowledge-core-session-binding.json'));
  const response=await f.call();
  assert.equal(response.isError,undefined,JSON.stringify(response));
  assert.equal(f.prompts.length,1);
  const text=f.prompts[0].join(' ');
  assert.match(text,new RegExp(f.workflowId));
  assert.match(text,/old session.*children.*stopped/i);
  assert.match(text,/partial.*kept/i);
  assert.deepEqual(fs.readFileSync(path.join(f.root,'.agents/orchestration/runtime/.knowledge-core-session-binding.json')),original);
  assert.equal(JSON.parse(fs.readFileSync(f.runtimeFile)).execution.project_knowledge.owner_transfers.length,1);
  assert.equal((await f.call()).isError,undefined);
  assert.equal(f.prompts.length,1);
  const reopened=setup(t,{mode:'observe',workflowId:'unused',withAdvisor:false});
  const tool=reopened.registered.find(tool=>tool.name==='knowledge_core_bind');
  assert.equal((await tool.execute('reopen',{workflow_id:f.workflowId},undefined,()=>{},f.next)).isError,undefined);
  assert.equal(f.prompts.length,1);
});

test('bind_takeover: declined dismissed aborted and unsupported callers write nothing', async t => {
  for(const mode of ['no','dismiss','abort','missing UI','sub','checkpoint','enforce']) {
    await t.test(mode,async t=>{
      const f=takeoverFixture(t);
      const signal={aborted:false};
      f.next.ui.confirm=async (...args)=>{
        f.prompts.push(args);
        if(mode==='abort') signal.aborted=true;
        return mode==='dismiss'?undefined:mode==='abort';
      };
      if(mode==='missing UI') f.next.hasUI=false;
      if(mode==='sub') f.next.agent={kind:'sub'};
      if(['checkpoint','enforce'].includes(mode)) {
        const state=JSON.parse(fs.readFileSync(f.runtimeFile));
        state.execution.advisor_reconciliation={mode,ledger_ref:f.ledgerRef};
        fs.writeFileSync(f.runtimeFile,JSON.stringify(state));
      }
      const before=f.inventory();
      const result=await f.call(f.next,signal);
      assert.equal(result.isError,true,JSON.stringify(result));
      assert.deepEqual(f.inventory(),before);
      assert.equal(f.prompts.length,['no','dismiss','abort'].includes(mode)?1:0);
    });
  }
});

test('bind_takeover: changed owner during confirmation refuses without selection or evidence writes', async t=>{
  const f=takeoverFixture(t);
  const binding=path.join(f.root,'.agents/orchestration/runtime/.knowledge-core-session-binding.json');
  let changed;
  f.next.ui.confirm=async (...args)=>{
    f.prompts.push(args);
    const value=JSON.parse(fs.readFileSync(binding));
    value.session_sha256='f'.repeat(64);
    fs.writeFileSync(binding,JSON.stringify(value));
    changed=f.inventory();
    return true;
  };
  const result=await f.call();
  assert.equal(f.prompts.length,1);
  assert.equal(result.isError,true,JSON.stringify(result));
  assert.deepEqual(f.inventory(),changed);
});

test('bind_takeover: fresh and same owner binds never prompt and schema stays workflow-only', async t=>{
  const f=takeoverFixture(t);
  assert.deepEqual(Object.keys(f.tool.parameters.shape),['workflow_id']);
  fs.unlinkSync(path.join(f.root,'.agents/orchestration/runtime/.knowledge-core-session-binding.json'));
  assert.equal((await f.call({...f.context,hasUI:true,ui:f.next.ui})).isError,undefined);
  assert.equal(f.prompts.length,0);
  assert.equal((await f.call({...f.context,hasUI:true,ui:f.next.ui})).isError,undefined);
  assert.equal(f.prompts.length,0);
});

test('bind_takeover: published description explains stopped-session confirmation and kept edits',t=>{
  const f=setup(t),tool=f.registered.find(t=>t.name==='knowledge_core_bind');
  assert.deepEqual(Object.keys(tool.parameters.shape),['workflow_id']);
  assert.match(tool.description,/take.?over/i);
  assert.match(tool.description,/confirm/i);
  assert.match(tool.description,/children.*stop|stop.*children/i);
  assert.match(tool.description,/partial|edits/i);
});

test('core binding tool refuses legacy workflows and non-main sessions without advisor enrollment', async t => {
  const f = setup(t);
  const core = f.registered.find(tool => tool.name === 'knowledge_core_bind');
  const before = fs.readFileSync(f.runtimeFile);
  const call = (ctx, signal) => core.execute('core-bind-call', {workflow_id:f.workflowId}, signal, () => {}, ctx);
  const legacy = await call(f.context);
  assert.equal(legacy.isError, true);
  assert.match(legacy.content[0].text, /live v6 delivery candidate/);
  const sub = await call({...f.context, agent:{kind:'sub'}});
  assert.equal(sub.isError, true);
  assert.match(sub.content[0].text, /actual main session file required/);
  const cancelled = await call(f.context, {aborted:true});
  assert.equal(cancelled.isError, true);
  assert.match(cancelled.content[0].text, /cancelled/);
  assert.deepEqual(fs.readFileSync(f.runtimeFile), before);
  assert.equal(fs.existsSync(f.ledgerFile), false);
  assert.equal(fs.existsSync(path.join(f.root, '.agents/orchestration/runtime/.knowledge-core-session-binding.json')), false);
});

test('F1 external runtime persistence binds the real main session without inventory manifest', async t => {
  const f = setup(t);
  const response = await f.bind();
  assert.equal(response.isError, undefined);
  assert.equal(response.details.status, 'bound');
  assert.equal(response.details.workflow_id, f.workflowId);
  assert.equal(findBoundLedger(f.root, f.mainFile)?.workflow_id, f.workflowId);
  const ledger = loadLedger(f.root, f.workflowId);
  assert.equal(ledger.inventory.sessions.length, 1);
  assert.equal(ledger.inventory.sessions[0].kind, 'main');
  assert.equal(ledger.inventory.sessions[0].advisor_state, 'enabled');
  assert.equal(ledger.inventory.attestation, 'unverified');
  assert.equal(ledger.mode, 'observe', 'ledger mode is not runtime checkpoint mode');
  assert.equal(ledger.pending_review, undefined);
  assert.equal(f.runtime.execution.advisor_reconciliation.mode, 'checkpoint',
    'binding must not rewrite the workflow runtime');
});

test('F1 repeated tool bind is idempotent and does not reset existing evidence', async t => {
  const f = setup(t);
  assert.equal((await f.bind()).details.status, 'bound');
  const saved = fs.readFileSync(f.ledgerFile);
  const result = await f.bind();
  assert.equal(result.details.status, 'already_bound');
  assert.deepEqual(fs.readFileSync(f.ledgerFile), saved);
});

test('F1 non-checkpoint workflow is not silently opted in or registered', async t => {
  for (const mode of ['observe', 'enforce']) {
    await t.test(mode, async t1 => {
      const f = setup(t1, { mode });
      const response = await f.bind();
      assert.equal(response.isError, true);
      assert.match(response.content[0].text, /workflow_not_checkpoint_enabled/);
      assert.equal(fs.existsSync(f.ledgerFile), false);
      assert.equal(f.runtime.execution.advisor_reconciliation.mode, mode);
    });
  }
});

test('F1 subagent and unknown session identities cannot create main binding', async t => {
  const f = setup(t);
  const sub = await f.bind(f.workflowId, { ...f.context, agent: { kind: 'sub' } });
  assert.equal(sub.isError, true);
  assert.match(sub.content[0].text, /main OMP session context required/);
  const missing = await f.bind(f.workflowId, {
    ...f.context, sessionManager: { getSessionFile: () => undefined }
  });
  assert.equal(missing.isError, true);
  assert.match(missing.content[0].text, /native_main_session_file_unavailable/);
  assert.equal(fs.existsSync(f.ledgerFile), false);
});

test('F1 invalid workflow IDs, missing runtime, and cancelled calls do not write', async t => {
  const f = setup(t);
  const invalid = await f.bind('../other');
  assert.equal(invalid.isError, true);
  const missing = await f.bind('NOT_PRESENT');
  assert.equal(missing.isError, true);
  assert.match(missing.content[0].text, /ENOENT/);
  const cancelled = await f.bind(f.workflowId, f.context, { aborted: true });
  assert.equal(cancelled.isError, true);
  assert.match(cancelled.content[0].text, /cancelled/);
  assert.equal(fs.existsSync(f.ledgerFile), false);
});

test('F1 refuses cross-workflow reuse of the same main OMP session', async t => {
  const f = setup(t);
  assert.equal((await f.bind()).details.status, 'bound');
  const previous = fs.readFileSync(f.ledgerFile);
  const other = 'F1_OTHER';
  const otherRuntime = {
    ...f.runtime,
    workflow_id: other,
    execution: {
      ...f.runtime.execution,
      advisor_reconciliation: {
        mode: 'checkpoint',
        ledger_ref: `.agents/orchestration/runtime/${other}-evidence/advisor-concerns.json`
      }
    }
  };
  fs.writeFileSync(path.join(f.root, '.agents', 'orchestration', 'runtime', `${other}.json`),
    JSON.stringify(otherRuntime));
  const result = await f.bind(other);
  assert.equal(result.isError, true);
  assert.match(result.content[0].text, /session_bound_to_other_workflow/);
  assert.deepEqual(fs.readFileSync(f.ledgerFile), previous);
  assert.equal(fs.existsSync(path.join(f.root, otherRuntime.execution.advisor_reconciliation.ledger_ref)), false);
});

test('F1 rejects non-running/malformed workflow runtime without inventing checkpoint', async t => {
  const f = setup(t);
  f.runtime.status = 'completed';
  f.saveRuntime();
  let out = await f.bind();
  assert.equal(out.isError, true);
  assert.match(out.content[0].text, /checkpoint_binding_requires_running_workflow/);
  f.runtime.status = 'running';
  f.runtime.execution.advisor_reconciliation.ledger_ref = 'invalid';
  f.saveRuntime();
  out = await f.bind();
  assert.equal(out.isError, true);
  assert.match(out.content[0].text, /invalid_checkpoint_ledger_reference/);
  assert.equal(fs.existsSync(f.ledgerFile), false);
});

test('F1 explicit binding and native write auto-binding reuse one ledger', async t => {
  const f = setup(t);
  f.handlers.get('tool_result')({
    toolName: 'write', isError: false, input: { path: f.runtimeFile }
  }, f.context);
  assert.equal(loadLedger(f.root, f.workflowId).inventory.sessions.length, 1);
  const before = fs.readFileSync(f.ledgerFile);
  assert.equal((await f.bind()).details.status, 'already_bound');
  assert.deepEqual(fs.readFileSync(f.ledgerFile), before);
});

test('F1 explicit binding enables existing code_reviewer lifecycle marker without native write', async t => {
  const f = setup(t);
  assert.equal((await f.bind()).details.status, 'bound');
  const dispatched = f.handlers.get('tool_call')({
    toolName: 'task', toolCallId: 'review-tool-1',
    input: { context: 'review', tasks: [{ agent: 'code_reviewer', task: 'review' }] }
  }, f.context);
  assert.equal(dispatched, undefined);
  f.bus.get('task:subagent:lifecycle')({
    agent: 'code_reviewer', status: 'completed', id: 'reviewer-1',
    parentToolCallId: 'review-tool-1', index: 0,
    sessionFile: path.join(f.sessions, 'reviewer.jsonl')
  });
  const ledger = loadLedger(f.root, f.workflowId);
  assert.equal(ledger.pending_review?.state, 'pending');
  assert.equal(ledger.pending_review?.dispatch_cycle, 0);
});

test('F1 DIRECT session does not register workflow until explicitly called', async t => {
  const f = setup(t);
  const result = f.handlers.get('tool_call')({
    toolName: 'task', toolCallId: 'direct-task',
    input: { agent: 'implementer', task: 'direct change' }
  }, f.context);
  assert.equal(result, undefined);
  assert.equal(fs.existsSync(f.ledgerFile), false);
});

test('advisor warning does not bypass independent core claim admission', async t=>{
  const f=setup(t);
  assert.equal((await f.bind()).details.status,'bound');
  const call=f.handlers.get('tool_call');
  assert.equal(call({toolName:'task',toolCallId:'old-review',input:{agent:'code_reviewer',task:'review'}},f.context),undefined);
  f.bus.get('task:subagent:lifecycle')({agent:'code_reviewer',status:'completed',id:'reviewer-1',
    parentToolCallId:'old-review',index:0,sessionFile:path.join(f.sessions,'reviewer.jsonl')});
  assert.equal(loadLedger(f.root,f.workflowId).pending_review.state,'pending');
  const root='.agents/orchestration/runtime/',prefix=root+f.workflowId+'-evidence/';
  const hash=raw=>crypto.createHash('sha256').update(raw).digest('hex');
  const put=(ref,value)=>{
    const raw=Buffer.from(JSON.stringify(value));
    fs.mkdirSync(path.dirname(path.join(f.root,ref)),{recursive:true});
    fs.writeFileSync(path.join(f.root,ref),raw);
    return {ref,sha256:hash(raw)};
  };
  const policy=put(prefix+'knowledge-policy.json',{fixture:true});
  const boundary=put(prefix+'boundary.json',{contract:'knowledge-core-review-boundary/v1',
    workflow_id:f.workflowId,dispatch_id:'next-review',role:'code_reviewer',state:'CODE_REVIEW',intent_digest:'a'.repeat(64)});
  const decision=put(prefix+'decision.json',{contract:'orchestrator-transition-decision/v1',
    workflow_id:f.workflowId,from_state:'TESTING',to_state:'CODE_REVIEW',event:'tests_passed',guard:'fixture'});
  f.runtime.workflow_definition_version=6;
  f.runtime.active_agent='code_reviewer';
  f.runtime.history=[{from_state:'TESTING',to_state:'CODE_REVIEW',event:'tests_passed',guard:'fixture',ordinary_decision:decision}];
  f.runtime.execution.project_knowledge={mode:'knowledge-v2',adoption_ref:'workflow-definition:6/default-knowledge-v2',
    policy,intent:{sha256:'a'.repeat(64)},expected_review:boundary};
  f.saveRuntime();
  put(root+'.knowledge-core-session-binding.json',{contract:'knowledge-core-session-binding/v1',
    workflow_id:f.workflowId,state_ref:root+f.workflowId+'.json',workspace:fs.realpathSync(f.root),
    session_sha256:hash(Buffer.from(fs.realpathSync(f.mainFile)))});
  put(root+'.knowledge-core-worktree-lease.json',{contract:'knowledge-core-worktree-lease/v1',workflow_id:f.workflowId,boundary});
  const before=fs.readFileSync(f.runtimeFile);
  const evidenceDir=path.join(f.root,prefix);
  const beforeFiles=new Map(fs.readdirSync(evidenceDir).map(name=>[name,fs.readFileSync(path.join(evidenceDir,name))]));
  const verdict=call({toolName:'task',toolCallId:'next-review-tool',input:{agent:'code_reviewer',
    task:'Review\nKNOWLEDGE_CORE_BOUNDARY next-review '+boundary.sha256}},f.context);
  assert.equal(verdict?.block, true, 'synthetic core policy must refuse admission');
  assert.match(verdict.reason, /^Knowledge core candidate:/);
  assert.doesNotMatch(verdict.reason, /previous reviewer completion is still pending/);
  assert.deepEqual(fs.readFileSync(f.runtimeFile),before);
  for (const [name, bytes] of beforeFiles) {
    assert.deepEqual(fs.readFileSync(path.join(evidenceDir,name)),bytes);
  }
  assert.equal(loadLedger(f.root,f.workflowId).pending_review.state,'pending');
});
