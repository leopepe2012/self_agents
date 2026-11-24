import assert from 'node:assert/strict';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { test } from 'node:test';
import advisorReconciliationGate from '../../.omp/extensions/advisor-reconciliation-gate.mjs';
import { findBoundLedger, loadLedger } from '../scripts/advisor-reconciliation-core.mjs';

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
    registered[0].execute('bind-call', { workflow_id: id }, signal, () => {}, ctx);
  const ledgerFile = path.join(root, ledgerRef);
  return { root, sessions, mainFile, runtime, runtimeFile, saveRuntime, workflowId, ledgerRef,
    registered, handlers, bus, context, bind, ledgerFile };
}

test('F1 preserves its essential role-bound bootstrap alongside the knowledge arm tool', t => {
  const f = setup(t);
  assert.equal(f.registered.length, 2);
  assert.equal(f.registered[1].name, 'knowledge_dispatch_arm');
  assert.deepEqual(Object.keys(f.registered[1].parameters.shape), ['workflow_id', 'dispatch_id', 'role']);
  assert.equal(f.registered[0].name, 'advisor_checkpoint_bind');
  assert.equal(f.registered[0].loadMode, 'essential');
  assert.deepEqual(Object.keys(f.registered[0].parameters.shape), ['workflow_id']);
  assert.equal(fs.existsSync(f.ledgerFile), false, 'tool registration must be side-effect free');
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
