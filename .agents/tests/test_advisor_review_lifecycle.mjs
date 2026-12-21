import assert from 'node:assert/strict';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { test } from 'node:test';
import advisorReconciliationGate from '../../.omp/extensions/advisor-reconciliation-gate.mjs';
import * as advisorCore from '../scripts/advisor-reconciliation-core.mjs';
import * as advisorEnforcement from '../scripts/advisor-reconciliation-enforcement.mjs';

const requireExport = (module, name) => (...args) => {
  if (typeof module[name] !== 'function') throw new Error(`${name} unavailable`);
  return module[name](...args);
};
const loadLedger = requireExport(advisorCore, 'loadLedger');
const newLedger = requireExport(advisorCore, 'newLedger');
const registerInventory = requireExport(advisorCore, 'registerInventory');
const saveLedger = requireExport(advisorCore, 'saveLedger');
const completionAssessment = requireExport(advisorEnforcement, 'completionAssessment');

function fixture(t, { bind = true, state = 'CODE_REVIEW' } = {}) {
  const root = fs.mkdtempSync(path.join(os.tmpdir(), 'advisor-review-event-'));
  t.after(() => fs.rmSync(root, { recursive: true, force: true }));
  const workflowId = 'REVIEW_E1';
  const sessionRoot = path.join(root, 'sessions');
  const mainFile = path.join(sessionRoot, 'main.jsonl');
  fs.mkdirSync(sessionRoot, { recursive: true });
  fs.writeFileSync(mainFile, '{}\n');
  const runtimeDir = path.join(root, '.agents', 'orchestration', 'runtime');
  fs.mkdirSync(runtimeDir, { recursive: true });
  const ledger = newLedger(workflowId);
  if (bind) {
    registerInventory(ledger, {
      sessions_root: sessionRoot, expected_dispatch_ids: [],
      sessions: [{ session_id: 'main1', kind: 'main', role: 'main', session_file: 'main.jsonl', advisor_state: 'disabled' }]
    });
    saveLedger(root, ledger);
  }
  fs.writeFileSync(path.join(runtimeDir, `${workflowId}.json`), JSON.stringify({
    workflow_id: workflowId, workflow_name: 'wf_quick_update', current_state: state, status: 'running'
  }));
  const hooks = new Map();
  const events = new Map();
  advisorReconciliationGate({ on: (name, callback) => hooks.set(name, callback), events: { on: (name, callback) => events.set(name, callback) } });
  const ctx = { cwd: root, agent: { kind: 'main' }, sessionManager: { getSessionFile: () => mainFile } };
  const dispatch = (id = 'tool-1', input = { context: 'review', tasks: [{ agent: 'code_reviewer', task: 'review' }] }, context = ctx) =>
    hooks.get('tool_call')({ toolName: 'task', toolCallId: id, input }, context);
  const lifecycle = (overrides = {}) => events.get('task:subagent:lifecycle')({
    status: 'completed', agent: 'code_reviewer', id: 'reviewer-1', index: 0,
    parentToolCallId: 'tool-1', sessionFile: path.join(sessionRoot, 'reviewer-1.jsonl'), ...overrides
  });
  const getLedger = () => loadLedger(root, workflowId);
  const ledgerFile = path.join(runtimeDir, `${workflowId}-evidence`, 'advisor-concerns.json');
  return { root, mainFile, workflowId, ctx, dispatch, lifecycle, getLedger, ledgerFile, hooks };
}

test('native reviewer lifecycle records a compact obligation without collecting notes', t => {
  const f = fixture(t);
  f.dispatch(); f.lifecycle();
  const ledger = f.getLedger();
  assert.equal(ledger.pending_review.state, 'pending');
  assert.equal(ledger.pending_review.review_state, 'CODE_REVIEW');
  assert.match(ledger.pending_review.invocation_key, /^[0-9a-f]{64}$/);
  assert.deepEqual(ledger.scan.watermarks, {});
  assert.deepEqual(ledger.concerns, []);
});

test('duplicate completion is idempotent, redispatch is not silently merged', t => {
  const f = fixture(t);
  f.dispatch(); f.lifecycle();
  const once = fs.readFileSync(f.ledgerFile, 'utf8');
  f.lifecycle();
  assert.equal(fs.readFileSync(f.ledgerFile, 'utf8'), once);
  f.dispatch('tool-2');
  f.lifecycle({ parentToolCallId: 'tool-2', id: 'reviewer-2' });
  assert.equal(f.getLedger().pending_review.state, 'conflict');
});

test('a failed reviewer is not a clean completed review and may be redispatched', t => {
  const f = fixture(t);
  f.dispatch(); f.lifecycle({ status: 'failed' });
  assert.equal(f.getLedger().pending_review.state, 'failed');
  f.dispatch('tool-2'); f.lifecycle({ parentToolCallId: 'tool-2', id: 'reviewer-2' });
  assert.equal(f.getLedger().pending_review.state, 'pending');
});

test('unbound/direct sessions do not create ledger or false positive', t => {
  const f = fixture(t, { bind: false });
  const beforeWarn = console.warn;
  const seen = [];
  console.warn = message => seen.push(message);
  try { f.dispatch(); f.lifecycle(); }
  finally { console.warn = beforeWarn; }
  assert.equal(fs.existsSync(f.ledgerFile), false);
  assert.deepEqual(seen, [], 'ordinary direct sessions should not emit false diagnostics');
});

test('child and unrelated task calls cannot establish reviewer workflow binding', t => {
  const f = fixture(t);
  f.dispatch('tool-1', { agent: 'code_reviewer' }, { ...f.ctx, agent: { kind: 'sub' } });
  f.dispatch('tool-2', { context: 'x', tasks: [{ agent: 'tester' }] });
  const warning = console.warn;
  console.warn = () => {};
  try { f.lifecycle(); }
  finally { console.warn = warning; }
  assert.equal(f.getLedger().pending_review, undefined);
});

test('unknown native reviewer invocation identity cannot write a marker', t => {
  const f = fixture(t);
  f.dispatch();
  const warning = console.warn;
  const seen = [];
  console.warn = value => seen.push(value);
  try { f.lifecycle({ sessionFile: undefined }); }
  finally { console.warn = warning; }
  assert.equal(f.getLedger().pending_review, undefined);
  assert.match(seen.join(' '), /native_child_not_recorded|identity_unknown/);
});

test('reviewer event is tied to its original verified review state', t => {
  const f = fixture(t, { state: 'DIFF_REVIEW' });
  f.dispatch('tool-1', { agent: 'code_reviewer', task: 'review' });
  f.lifecycle();
  assert.equal(f.getLedger().pending_review.review_state, 'DIFF_REVIEW');
});

test('damaged advisor ledger does not veto main or child task dispatch', t => {
  const f = fixture(t);
  const corrupted = Buffer.from('{"invalid":');
  fs.writeFileSync(f.ledgerFile, corrupted);
  const main = f.dispatch('damaged-main', {agent:'code_reviewer',task:'review'});
  const child = f.dispatch('damaged-child', {agent:'code_reviewer',task:'review'}, {...f.ctx, agent:{kind:'sub'}});
  assert.equal(main, undefined);
  assert.equal(child, undefined);
  assert.deepEqual(fs.readFileSync(f.ledgerFile), corrupted);
  const store = path.join(f.root, '.agents', 'orchestration', 'runtime', '.advisor-unassigned');
  assert.ok(fs.existsSync(store), 'damaged-ledger diagnostics must survive outside the ledger');
  const documents = [];
  const visit = dir => {
    for (const entry of fs.readdirSync(dir, {withFileTypes:true})) {
      const file = path.join(dir, entry.name);
      if (entry.isDirectory()) visit(file);
      else {
        try { documents.push(JSON.parse(fs.readFileSync(file, 'utf8'))); } catch {}
      }
    }
  };
  visit(store);
  const warnings = documents.filter(value => value.contract === 'advisor-warning/v1');
  assert.ok(warnings.length >= 1, 'damaged-ledger diagnostic must be persisted outside the ledger');
  assert.ok(warnings.length <= 2, 'main and child dispatches must not duplicate warnings');
  for (const warning of warnings) assert.equal(warning.workflow_id, undefined);
});

test('workflow lookup isolates two ledgers without session binding', t => {
  const f = fixture(t);
  const other = newLedger('OTHER_WF');
  registerInventory(other, { sessions_root: path.dirname(f.mainFile), expected_dispatch_ids: [],
    sessions: [{ session_id: 'main_2', kind: 'main', role: 'main', session_file: 'main.jsonl', advisor_state: 'disabled' }] });
  saveLedger(f.root, other);
  assert.equal(loadLedger(f.root, f.workflowId).workflow_id, f.workflowId);
  assert.equal(loadLedger(f.root, 'OTHER_WF').workflow_id, 'OTHER_WF');
});

test('p1-v010: checkpoint review stays with its workflow across main session change without binding transfer', async t => {
  const root = fs.mkdtempSync(path.join(os.tmpdir(), 'advisor-review-p1-'));
  t.after(() => fs.rmSync(root, { recursive: true, force: true }));
  const workflowId = 'P1_ADV';
  const sessions = path.join(root, 'sessions');
  fs.mkdirSync(sessions, { recursive: true });
  const mainA = path.join(sessions, 'main-a.jsonl');
  const mainB = path.join(sessions, 'main-b.jsonl');
  fs.writeFileSync(mainA, '{"type":"session"}\n');
  fs.writeFileSync(mainB, '{"type":"session"}\n');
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
  const ledger = newLedger(workflowId);
  saveLedger(root, ledger);
  const hooks = new Map(), events = new Map();
  advisorReconciliationGate({
    on: (name, callback) => hooks.set(name, callback),
    events: { on: (name, callback) => events.set(name, callback) }
  });
  const ctx = file => ({ cwd: root, agent: { kind: 'main' }, sessionManager: { getSessionFile: () => file } });
  const childFile = path.join(sessions, 'reviewer-child.jsonl');
  fs.writeFileSync(childFile, '{}\n');
  const callback = id => ({
    parentToolCallId: id, index: 0, agent: 'code_reviewer', id: 'reviewer-child-1',
    status: 'completed', sessionFile: childFile
  });
  assert.equal(hooks.get('tool_call')({
    toolName: 'task', toolCallId: 'review-call-a',
    input: { context: 'review', tasks: [{ agent: 'code_reviewer', task: 'review' }] }
  }, ctx(mainA)), undefined);
  events.get('task:subagent:lifecycle')(callback('review-call-a'));
  assert.equal(loadLedger(root, workflowId).pending_review?.state, 'pending',
    'workflow-scoped checkpoint review must be retained without a session binding');
  const ledgerFile = path.join(root, ledgerRef);
  const before = fs.readFileSync(ledgerFile);
  const assessment = completionAssessment(root, workflowId);
  assert.equal(assessment.workflow_id, workflowId);
  assert.deepEqual(fs.readFileSync(ledgerFile), before,
    'observing from another main session must not transfer or rewrite the workflow ledger');
  events.get('task:subagent:lifecycle')(callback('review-call-a'));
  assert.deepEqual(fs.readFileSync(ledgerFile), before, 'exact duplicate completion is idempotent');
  assert.equal(fs.existsSync(path.join(evidenceDir, 'core-session-binding.json')), false);
});
test('read-only session_stop remains inert for a running checkpoint or unenrolled workflow', async t => {
  const f = fixture(t);
  f.dispatch(); f.lifecycle();
  const original = fs.readFileSync(f.ledgerFile, 'utf8');
  assert.equal(await f.hooks.get('session_stop')({}, f.ctx), undefined);
  assert.equal(fs.readFileSync(f.ledgerFile, 'utf8'), original);
});
