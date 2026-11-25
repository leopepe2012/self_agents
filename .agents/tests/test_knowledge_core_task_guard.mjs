import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import crypto from 'node:crypto';
import { createCoreTaskGuard } from '../scripts/knowledge-core-task-guard.mjs';

const hash = bytes => crypto.createHash('sha256').update(bytes).digest('hex');
function fixture(t) {
  const root = fs.mkdtempSync(path.join(os.tmpdir(), 'core-task-'));
  t.after(() => fs.rmSync(root, { recursive: true, force: true }));
  const dir = '.agents/orchestration/runtime/';
  const workflow = 'wf-test';
  const stateRef = dir + workflow + '.json';
  const leaseRef = dir + '.knowledge-core-worktree-lease.json';
  const put = (ref, value) => {
    fs.mkdirSync(path.dirname(path.join(root, ref)), { recursive: true });
    const raw = Buffer.from(JSON.stringify(value));
    fs.writeFileSync(path.join(root, ref), raw);
    return { ref, sha256: hash(raw) };
  };
  const boundary = put(dir + workflow + '-evidence/boundary.json', {
    contract: 'knowledge-core-boundary/v1', workflow_id: workflow, dispatch_id: 'd1',
    role: 'implementer', state: 'IMPLEMENTATION', intent_digest: 'a'.repeat(64)
  });
  const state = { workflow_id: workflow, workflow_definition_version: 6, workflow_name: 'wf_quick_update',
    status: 'running', current_state: 'IMPLEMENTATION', active_agent: 'implementer',
    execution: { project_knowledge: { mode: 'knowledge-v2', adoption_ref: 'workflow-definition:6/default-knowledge-v2',
      intent: { sha256: 'a'.repeat(64) }, outstanding_boundary: boundary } } };
  put(stateRef, state);
  const lease = { contract: 'knowledge-core-worktree-lease/v1', workflow_id: workflow, boundary };
  put(leaseRef, lease);
  const ctx = { cwd: root, agent: { kind: 'main' }, sessionManager: { getSessionFile: () => 'main.jsonl' } };
  const event = { toolName: 'task', toolCallId: 'call-1', input: { tasks: [
    { agent: 'implementer', task: 'Assignment\nKNOWLEDGE_CORE_BOUNDARY d1 ' + boundary.sha256 }
  ] } };
  return { root, state, stateRef, leaseRef, put, ctx, event, boundary, workflow };
}

test('core task consumes one claim independent of advisor ledger', t => {
  const f = fixture(t);
  let calls = 0;
  const guard = createCoreTaskGuard((root, workflow, expected, request) => {
    calls++;
    assert.equal(workflow, f.workflow);
    assert.equal(expected, hash(fs.readFileSync(path.join(root, f.stateRef))));
    const req = JSON.parse(fs.readFileSync(path.join(root, request.ref), 'utf8'));
    assert.deepEqual(req.boundary, f.boundary);
    f.state.execution.project_knowledge.dispatch_claim = req.claim;
    f.put(f.stateRef, f.state);
  });
  assert.equal(guard.before(f.event, f.ctx), undefined);
  assert.equal(guard.before(f.event, f.ctx).block, true);
  assert.equal(calls, 1);
});

test('missing marker, wrong role, nested or mixed task fail closed', t => {
  const f = fixture(t);
  const guard = createCoreTaskGuard(() => assert.fail('must not claim'));
  const attempt = (items, ctx=f.ctx) => guard.before({ ...f.event, input: { tasks: items } }, ctx);
  const item = f.event.input.tasks[0];
  assert.equal(attempt([{ ...item, task: 'Assignment' }]).block, true);
  assert.equal(attempt([{ ...item, agent: 'tester' }]).block, true);
  assert.equal(attempt([item], { ...f.ctx, agent: { kind: 'sub' } }).block, true);
  assert.equal(attempt([item, item]).block, true);
});

test('no lease leaves ordinary task alone; marked task refuses', t => {
  const f = fixture(t);
  fs.unlinkSync(path.join(f.root, f.leaseRef));
  const guard = createCoreTaskGuard(() => assert.fail('must not claim'));
  assert.equal(guard.before({ ...f.event, input: { agent: 'implementer', task: 'ordinary task' } }, f.ctx), undefined);
  assert.equal(guard.before(f.event, f.ctx).block, true);
});

test('claim publication failure remains blocked and preserves lease', t => {
  const f = fixture(t);
  const guard = createCoreTaskGuard(() => { throw new Error('CAS refused'); });
  assert.equal(guard.before(f.event, f.ctx).block, true);
  assert.ok(fs.existsSync(path.join(f.root, f.leaseRef)));
});
