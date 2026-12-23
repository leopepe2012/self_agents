import assert from 'node:assert/strict';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import crypto from 'node:crypto';
import { test } from 'node:test';
import { execFileSync } from 'node:child_process';
import { fileURLToPath } from 'node:url';
import advisorReconciliationGate from '../../.omp/extensions/advisor-reconciliation-gate.mjs';
import * as advisorCore from '../scripts/advisor-reconciliation-core.mjs';

const REPO = fileURLToPath(new URL('../../', import.meta.url));
const hash = bytes => crypto.createHash('sha256').update(bytes).digest('hex');

function zodStub() {
  const make = () => {
    const node = {};
    for (const name of ['string', 'number', 'boolean', 'array', 'record', 'any', 'unknown',
      'literal', 'enum', 'nativeEnum', 'bigint', 'date', 'null', 'undefined']) {
      node[name] = () => make();
    }
    node.object = shape => ({ shape, ...make() });
    node.union = options => ({ options, ...make() });
    node.intersection = options => ({ options, ...make() });
    for (const name of ['regex', 'min', 'max', 'int', 'nonempty', 'optional', 'nullable',
      'default', 'describe', 'refine', 'transform']) {
      node[name] = () => make();
    }
    return node;
  };
  return make();
}

function freshWorkflowState(workflowId) {
  const model = fs.readFileSync(
    path.join(REPO, '.agents', 'orchestration', 'wf_quick_update', 'state-model.md'), 'utf8');
  const match = /## Runtime state template[\s\S]*?```json\r?\n([\s\S]*?)\r?\n```/.exec(model);
  const state = JSON.parse(match[1]);
  state.workflow_id = workflowId;
  state.metadata.updated_at = '2026-12-19T00:00:00Z';
  return state;
}

function freshWorkflowFixture(t, workflowIds) {
  const root = fs.mkdtempSync(path.join(os.tmpdir(), 'advisor-f1-fresh-'));
  execFileSync('git', ['init', '-q'], { cwd: root });
  fs.mkdirSync(path.join(root, '.git', 'info'), { recursive: true });
  fs.writeFileSync(path.join(root, '.git', 'info', 'exclude'), '.agents/orchestration/runtime/\n');
  fs.mkdirSync(path.join(root, '.agents'), { recursive: true });
  fs.cpSync(path.join(REPO, '.agents', 'scripts'), path.join(root, '.agents', 'scripts'), {
    recursive: true, filter: source => !source.includes('__pycache__')
  });
  fs.cpSync(path.join(REPO, '.agents', 'orchestration'), path.join(root, '.agents', 'orchestration'), {
    recursive: true,
    filter: source => path.relative(path.join(REPO, '.agents', 'orchestration'), source)
      .split(path.sep)[0] !== 'runtime'
  });
  const projectKnowledge = path.join(REPO, '.agents', 'project-knowledge.json');
  if (fs.existsSync(projectKnowledge)) {
    fs.copyFileSync(projectKnowledge, path.join(root, '.agents', 'project-knowledge.json'));
  }
  const runtimeDir = path.join(root, '.agents', 'orchestration', 'runtime');
  fs.mkdirSync(runtimeDir, { recursive: true });
  const runtimes = new Map();
  for (const workflowId of workflowIds) {
    const runtime = freshWorkflowState(workflowId);
    runtimes.set(workflowId, runtime);
    fs.mkdirSync(path.join(runtimeDir, `${workflowId}-evidence`), { recursive: true });
    fs.writeFileSync(path.join(runtimeDir, `${workflowId}.json`), JSON.stringify(runtime));
  }
  const sessions = path.join(root, 'sessions');
  fs.mkdirSync(sessions, { recursive: true });
  const mainA = path.join(sessions, 'main-a.jsonl');
  const mainB = path.join(sessions, 'main-b.jsonl');
  fs.writeFileSync(mainA, '{"type":"session"}\n');
  fs.writeFileSync(mainB, '{"type":"session"}\n');
  const registered = [];
  const hooks = new Map();
  const events = new Map();
  advisorReconciliationGate({
    zod: zodStub(),
    on: (name, callback) => hooks.set(name, callback),
    events: { on: (name, callback) => events.set(name, callback) },
    registerTool: tool => registered.push(tool)
  });
  const tools = new Map(registered.map(tool => [tool.name, tool]));
  const ctx = file => ({ cwd: root, agent: { kind: 'main' }, sessionManager: { getSessionFile: () => file } });
  const cleanupCtx = ctx(mainB);
  t.after(async () => {
    try { await hooks.get('session_shutdown')?.({}, cleanupCtx); }
    finally { fs.rmSync(root, { recursive: true, force: true }); }
  });
  return { root, sessions, mainA, mainB, runtimeDir, runtimes, registered, tools, hooks, events, ctx };
}

function toolValue(result) {
  if (result?.details !== undefined) return result.details;
  const part = result?.content?.find(item => item?.type === 'text');
  return part ? JSON.parse(part.text) : result;
}

function setup(t, { workflowIds = ['P1_W', 'P1_X'], mode = 'checkpoint' } = {}) {
  const root = fs.mkdtempSync(path.join(os.tmpdir(), 'advisor-f1-sessionless-'));
  const sessions = path.join(root, 'omp-sessions');
  fs.mkdirSync(sessions, { recursive: true });
  const sessionFiles = ['main-a.jsonl', 'main-b.jsonl'].map(name => {
    const file = path.join(sessions, name);
    fs.writeFileSync(file, '{"type":"session"}\n');
    return file;
  });
  const runtimeDir = path.join(root, '.agents', 'orchestration', 'runtime');
  fs.mkdirSync(runtimeDir, { recursive: true });
  const runtimes = new Map();
  for (const workflowId of workflowIds) {
    const ledgerRef = `.agents/orchestration/runtime/${workflowId}-evidence/advisor-concerns.json`;
    const runtime = {
      workflow_id: workflowId, workflow_name: 'wf_quick_update',
      workflow_definition_version: 6, current_state: 'CODE_REVIEW', active_agent: 'code_reviewer',
      status: 'running', approval: { status: 'approved' }, history: [],
      metadata: { raw_context: { agent_outputs: [] } },
      execution: {
        review_cycle: 0,
        ...(mode ? { advisor_reconciliation: { mode, ledger_ref: ledgerRef } } : {})
      }
    };
    runtimes.set(workflowId, runtime);
    fs.mkdirSync(path.join(root, `.agents/orchestration/runtime/${workflowId}-evidence`), { recursive: true });
    fs.writeFileSync(path.join(runtimeDir, `${workflowId}.json`), JSON.stringify(runtime));
  }
  const registered = [];
  const hooks = new Map();
  const events = new Map();
  advisorReconciliationGate({
    zod: zodStub(),
    on: (name, callback) => hooks.set(name, callback),
    events: { on: (name, callback) => events.set(name, callback) },
    registerTool: tool => registered.push(tool)
  });
  const tools = new Map(registered.map(tool => [tool.name, tool]));
  const ctx = file => ({ cwd: root, agent: { kind: 'main' }, sessionManager: { getSessionFile: () => file } });
  const cleanupCtx = ctx(sessionFiles[0]);
  t.after(async () => {
    try { await hooks.get('session_shutdown')?.({}, cleanupCtx); }
    finally { fs.rmSync(root, { recursive: true, force: true }); }
  });
  return { root, sessions, sessionFiles, runtimeDir, runtimes, registered, tools, hooks, events, ctx };
}

test('p1-v001: another main session inspects and continues by workflow ID without binding tools or touching unrelated work', async t => {
  const f = freshWorkflowFixture(t, ['P1_W', 'P1_X']);
  for (const name of ['inspect', 'submit', 'operation']) {
    assert.ok(f.tools.has(name), `required main operation tool '${name}' must be registered`);
  }
  for (const name of ['advisor_checkpoint_bind', 'knowledge_core_bind', 'knowledge_core_release', 'workflow_session_detach',
    'knowledge_dispatch_arm']) {
    assert.equal(f.tools.has(name), false, `binding or native-pilot arm tool '${name}' must not be registered`);
  }
  const runtimeW = path.join(f.runtimeDir, 'P1_W.json');
  const runtimeX = path.join(f.runtimeDir, 'P1_X.json');
  const beforeW = fs.readFileSync(runtimeW);
  const beforeX = fs.readFileSync(runtimeX);
  fs.unlinkSync(f.mainA);
  assert.equal(fs.existsSync(f.mainA), false, 'main A transcript/session file is absent');
  const ctxB = f.ctx(f.mainB);
  const inspect = f.tools.get('inspect');
  const inspected = await inspect.execute('inspect-a', { workflow_id: 'P1_W' }, undefined, () => {}, ctxB);
  assert.notEqual(inspected?.isError, true, JSON.stringify(inspected));
  const view = toolValue(inspected);
  assert.equal(view.workflow_id, 'P1_W');
  assert.equal(view.revision, hash(beforeW));
  assert.ok(Array.isArray(view.attempts));
  const operationId = 'P1_W:continuation-1';
  const submit = f.tools.get('submit');
  const submitted = await submit.execute('submit-continuation', {
    workflow_id: 'P1_W', expected_revision: view.revision, operation_id: operationId,
    action: 'bootstrap-publish', payload: {}
  }, undefined, () => {}, ctxB);
  assert.notEqual(submitted?.isError, true, JSON.stringify(submitted));
  const outcome = toolValue(submitted);
  assert.equal(outcome.workflow_id, 'P1_W');
  assert.equal(outcome.operation_id, operationId);
  assert.equal(outcome.action, 'bootstrap-publish');
  assert.equal(outcome.status, 'committed');
  assert.notEqual(outcome.revision, view.revision, 'W revision must advance on the eligible action');
  const afterW = fs.readFileSync(runtimeW);
  assert.notEqual(Buffer.compare(afterW, beforeW), 0, 'W state must change exactly once');
  assert.equal(hash(afterW), outcome.revision);
  assert.deepEqual(fs.readFileSync(runtimeX), beforeX, 'unrelated workflow X must remain byte-unchanged');
  const reopened = toolValue(await inspect.execute('inspect-b', { workflow_id: 'P1_W' }, undefined, () => {}, ctxB));
  assert.equal(reopened.revision, outcome.revision, 'reopening from another session observes the committed revision');
  const operation = f.tools.get('operation');
  const looked = await operation.execute('operation-lookup', { operation_id: operationId }, undefined, () => {}, ctxB);
  assert.notEqual(looked?.isError, true, JSON.stringify(looked));
  const lookedValue = toolValue(looked);
  assert.equal(lookedValue.status, 'committed');
  assert.equal(lookedValue.revision, outcome.revision);
  assert.deepEqual(lookedValue.result, outcome.result);
  const committedState = fs.readFileSync(runtimeW);
  const replayed = await submit.execute('submit-replay', {
    workflow_id: 'P1_W', expected_revision: view.revision, operation_id: operationId,
    action: 'bootstrap-publish', payload: {}
  }, undefined, () => {}, ctxB);
  assert.notEqual(replayed?.isError, true, JSON.stringify(replayed));
  const replayedValue = toolValue(replayed);
  assert.equal(replayedValue.revision, outcome.revision);
  assert.deepEqual(replayedValue.result, outcome.result);
  assert.deepEqual(fs.readFileSync(runtimeW), committedState, 'replay must not advance W a second time');
  assert.equal(fs.existsSync(path.join(f.runtimeDir, '.knowledge-core-session-binding.json')), false);
  assert.equal(fs.existsSync(path.join(f.runtimeDir, 'P1_W-evidence', 'core-session-binding.json')), false);
  assert.equal(fs.existsSync(path.join(f.runtimeDir, '.knowledge-core-worktree-lease.json')), false);
});

test('p1-v012: Windows case alias reopens workflow without selection', { skip: process.platform !== 'win32' && 'case aliases exist only on Windows' }, async t => {
  const f = freshWorkflowFixture(t, ['P1_ALIAS']);
  for (const name of ['inspect', 'advisor_checkpoint_bind', 'knowledge_core_bind', 'knowledge_core_release', 'workflow_session_detach',
    'knowledge_dispatch_arm']) {
    if (name === 'inspect') assert.ok(f.tools.has(name), 'inspect must be registered');
    else assert.equal(f.tools.has(name), false, `${name} must retire`);
  }
  const alias = {
    cwd: f.root.toUpperCase(),
    agent: { kind: 'main' },
    sessionManager: { getSessionFile: () => f.mainB.toUpperCase() }
  };
  const runtime = path.join(f.runtimeDir, 'P1_ALIAS.json');
  const before = fs.readFileSync(runtime);
  const result = await f.tools.get('inspect').execute('alias-inspect', { workflow_id: 'P1_ALIAS' }, undefined, () => {}, alias);
  assert.notEqual(result?.isError, true, JSON.stringify(result));
  const text = (result?.content || []).map(part => part?.text || '').join(' ') + JSON.stringify(result?.details ?? {});
  assert.match(text, /P1_ALIAS/);
  assert.deepEqual(fs.readFileSync(runtime), before);
  const sessionDir = path.join(f.root, '.agents', 'orchestration', 'runtime', '.advisor-sessions');
  assert.equal(fs.existsSync(sessionDir), false, 'reopening through a case alias must not create a selection journal');
  const workflow = fs.readFileSync(path.join(REPO, '.github', 'workflows', 'agent-contracts.yml'), 'utf8');
  assert.match(workflow, /Windows case alias reopens workflow without selection/,
    'Windows selector must run the new sessionless reopen canary');
  assert.doesNotMatch(workflow, /Windows case alias preserves advisor detach selection across reopen/,
    'obsolete detach selector must be retired');
});

test('advisor warning does not bypass independent core claim admission', async t => {
  const f = setup(t, { workflowIds: ['P1_WARN'] });
  const workflowId = 'P1_WARN';
  const runtimeDir = path.join(f.root, '.agents', 'orchestration', 'runtime');
  const ledgerRef = `.agents/orchestration/runtime/${workflowId}-evidence/advisor-concerns.json`;
  const ledgerFile = path.join(f.root, ledgerRef);
  const evidenceDir = path.join(f.root, `.agents/orchestration/runtime/${workflowId}-evidence`);
  const hook = f.hooks.get('tool_call');
  const lifecycle = f.events.get('task:subagent:lifecycle');
  const context = f.ctx(f.sessionFiles[0]);
  advisorCore.saveLedger(f.root, advisorCore.newLedger(workflowId));
  assert.equal(hook({
    toolName: 'task', toolCallId: 'old-review',
    input: { agent: 'code_reviewer', task: 'review' }
  }, context), undefined);
  const reviewerSession = path.join(f.sessions, 'reviewer.jsonl');
  fs.writeFileSync(reviewerSession, '{"type":"session"}\n');
  await lifecycle({
    agent: 'code_reviewer', status: 'completed', id: 'reviewer-1',
    parentToolCallId: 'old-review', index: 0, sessionFile: reviewerSession
  });
  const pendingLedger = advisorCore.loadLedger(f.root, workflowId);
  assert.equal(pendingLedger.pending_review?.state, 'pending');
  const pendingReview = { ...pendingLedger.pending_review };
  const boundaryBytes = Buffer.from(JSON.stringify({
    contract: 'knowledge-core-review-boundary/v1', workflow_id: workflowId,
    dispatch_id: 'next-review', role: 'code_reviewer', state: 'CODE_REVIEW',
    intent_digest: 'c'.repeat(64)
  }));
  const reviewBoundary = {
    ref: `.agents/orchestration/runtime/${workflowId}-evidence/review-boundary.json`,
    sha256: hash(boundaryBytes)
  };
  fs.writeFileSync(path.join(f.root, reviewBoundary.ref), boundaryBytes);
  const policyBytes = Buffer.from(JSON.stringify({ fixture: true }));
  const policyPointer = {
    ref: `.agents/orchestration/runtime/${workflowId}-evidence/knowledge-policy.json`,
    sha256: hash(policyBytes)
  };
  fs.writeFileSync(path.join(f.root, policyPointer.ref), policyBytes);
  const runtimeFile = path.join(runtimeDir, `${workflowId}.json`);
  const runtime = {
    ...f.runtimes.get(workflowId),
    execution: {
      review_cycle: 0,
      advisor_reconciliation: { mode: 'checkpoint', ledger_ref: ledgerRef },
      project_knowledge: {
        mode: 'knowledge-v2', adoption_ref: 'workflow-definition:6/default-knowledge-v2',
        policy: policyPointer, intent: { sha256: 'c'.repeat(64) },
        expected_review: { ref: reviewBoundary.ref, sha256: reviewBoundary.sha256 }
      }
    }
  };
  runtime.current_state = 'CODE_REVIEW';
  runtime.active_agent = 'code_reviewer';
  runtime.approval = { status: 'approved' };
  runtime.workflow_definition_version = 6;
  fs.writeFileSync(runtimeFile, JSON.stringify(runtime));
  const beforeRuntime = fs.readFileSync(runtimeFile);
  const beforeLedger = fs.readFileSync(ledgerFile);
  const beforeFiles = new Map(fs.readdirSync(evidenceDir).map(name =>
    [name, fs.readFileSync(path.join(evidenceDir, name))]));
  const verdict = hook({
    toolName: 'task', toolCallId: 'next-review-tool',
    input: { agent: 'code_reviewer', task: 'Review\nKNOWLEDGE_CORE_BOUNDARY next-review ' + reviewBoundary.sha256 }
  }, context);
  assert.equal(verdict?.block, true, 'independent core admission must refuse the unclaimed boundary marker');
  assert.match(verdict.reason, /^Knowledge: one fresh matching claim and role required\b/,
    'denial must come from the independent core claim admission guard');
  assert.doesNotMatch(verdict.reason,
    /previous reviewer completion is still pending|pending[ _-]?review|reviewer[ _-](?:completion|batch|reconciliation)|advisor|checkpoint/i,
    'core denial must not be replaced by an advisor pending-review refusal');
  assert.deepEqual(fs.readFileSync(runtimeFile), beforeRuntime);
  assert.deepEqual(fs.readdirSync(evidenceDir).sort(), [...beforeFiles.keys()].sort(),
    'the denial must not add or remove workflow evidence files');
  for (const [name, bytes] of beforeFiles) {
    assert.deepEqual(fs.readFileSync(path.join(evidenceDir, name)), bytes, `${name} must remain unchanged`);
  }
  assert.deepEqual(fs.readFileSync(ledgerFile), beforeLedger);
  const afterLedger = advisorCore.loadLedger(f.root, workflowId);
  assert.equal(afterLedger.pending_review?.state, 'pending');
  assert.deepEqual(afterLedger.pending_review, pendingReview);
});
