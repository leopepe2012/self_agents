import assert from 'node:assert/strict';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { spawnSync } from 'node:child_process';
import { test } from 'node:test';
import {
  newLedger, registerInventory, saveLedger, loadLedger,
  recordReviewerLifecycle
} from '../scripts/advisor-reconciliation-core.mjs';
import { run } from '../scripts/advisor-reconcile.mjs';

const note = id => ({ type: 'message', id, message: { role: 'assistant', content: [
  { type: 'toolCall', id: `call-${id}`, name: 'advise', arguments: { severity: 'concern', note:
    '**Target:** service.method\n**Issue:** retries can duplicate writes\n**Evidence:** fixture\n**Impact:** duplicate result\n**Action:** verify idempotency' } }
] } });

function fixture(t, { advisor = 'disabled' } = {}) {
  const root = fs.mkdtempSync(path.join(os.tmpdir(), 'advisor-stage2-'));
  t.after(() => fs.rmSync(root, { recursive: true, force: true }));
  const workflowId = 'CHECKPOINT_2';
  const runtimeDir = path.join(root, '.agents', 'orchestration', 'runtime');
  const evidenceDir = path.join(runtimeDir, `${workflowId}-evidence`);
  const sessionRoot = path.join(root, 'sessions');
  fs.mkdirSync(evidenceDir, { recursive: true });
  fs.mkdirSync(path.join(sessionRoot, 'main'), { recursive: true });
  fs.writeFileSync(path.join(sessionRoot, 'main.jsonl'), '{"type":"session"}\n');
  if (advisor === 'enabled') {
    fs.writeFileSync(path.join(sessionRoot, 'main', '__advisor.jsonl'), JSON.stringify(note('note-1')) + '\n');
  }
  const ledger = newLedger(workflowId);
  registerInventory(ledger, { sessions_root: sessionRoot, expected_dispatch_ids: [], sessions: [
    { session_id: 'main_1', kind: 'main', role: 'main', session_file: 'main.jsonl', advisor_state: advisor }
  ] });
  const reviewRef = `.agents/orchestration/runtime/${workflowId}-evidence/review.json`;
  const proofRef = `.agents/orchestration/runtime/${workflowId}-evidence/verification.json`;
  fs.writeFileSync(path.join(root, reviewRef), '{"accepted":true}\n');
  fs.writeFileSync(path.join(root, proofRef), '{"verified":true}\n');
  const runtime = {
    workflow_id: workflowId, workflow_name: 'wf_quick_update', current_state: 'CODE_REVIEW', status: 'running',
    artifacts: { review_report: reviewRef, test_report: proofRef }, approval: { status: 'approved' },
    testing: { cycle: 1 }, metadata: { raw_context: { agent_outputs: [] } },
    execution: { review_cycle: 1, advisor_reconciliation: { mode: 'checkpoint',
      ledger_ref: `.agents/orchestration/runtime/${workflowId}-evidence/advisor-concerns.json` } }
  };
  const runtimePath = path.join(runtimeDir, `${workflowId}.json`);
  const saveRuntime = () => fs.writeFileSync(runtimePath, JSON.stringify(runtime));
  saveRuntime();
  const call = args => spawnSync('git', args, { cwd: root, encoding: 'utf8' });
  assert.equal(call(['init', '-q']).status, 0);
  assert.equal(call(['-c', 'user.name=Stage2', '-c', 'user.email=stage2@example.invalid',
    'commit', '--allow-empty', '-qm', 'baseline']).status, 0);
  const lifecycle = (dispatchCycle = 0, override = {}) => recordReviewerLifecycle(ledger, 'CODE_REVIEW', {
    agent: 'code_reviewer', status: 'completed', id: 'reviewer-1', index: 0,
    parentToolCallId: 'tool-1', sessionFile: path.join(sessionRoot, 'reviewer-1.jsonl'),
    ...override
  }, dispatchCycle);
  const args = ['--root', root, '--workflow-id', workflowId];
  const ledgerFile = path.join(evidenceDir, 'advisor-concerns.json');
  return { root, workflowId, ledger, runtime, runtimePath, saveRuntime, reviewRef, proofRef,
    evidenceDir, sessionRoot, ledgerFile, args, lifecycle };
}

test('checkpoint requires native pending reviewer event before any transcript collection', t => {
  const f = fixture(t);
  saveLedger(f.root, f.ledger);
  const before = fs.readFileSync(f.ledgerFile);
  assert.throws(() => run(['reconcile', ...f.args]), /pending_review_missing/);
  assert.deepEqual(fs.readFileSync(f.ledgerFile), before);
  const checked = run(['check', ...f.args]);
  assert.equal(checked.status, 'incomplete');
  assert(checked.problems.includes('reviewer_completion_marker_missing'));
});

test('single reviewer event is bound to one read-only checkpoint receipt', t => {
  const f = fixture(t);
  f.lifecycle();
  saveLedger(f.root, f.ledger);
  const first = run(['reconcile', ...f.args]);
  assert.equal(first.status, 'reconciled');
  const ledger = loadLedger(f.root, f.workflowId);
  assert.equal(ledger.mode, 'checkpoint', 'the receipt lives in a checkpoint-mode ledger');
  assert.equal(ledger.pending_review.state, 'acknowledged');
  assert.equal(ledger.checkpoint.reconciliation.invocation_key, ledger.pending_review.invocation_key);
  assert.equal(ledger.pending_review.review_cycle, 1);
  const before = fs.readFileSync(f.ledgerFile);
  assert.equal(run(['reconcile', ...f.args]).status, 'already_reconciled');
  assert.deepEqual(fs.readFileSync(f.ledgerFile), before, 'replay must not scan or rewrite');
  const result = run(['check', ...f.args]);
  assert.equal(result.status, 'pass', JSON.stringify(result));
  assert(result.coverage_warnings.includes('session_lineage_unverified'));
  assert.deepEqual(fs.readFileSync(f.ledgerFile), before, 'check must be read-only');
});

test('checkpoint requires a checkpoint-mode runtime: retired observe and enforce modes are not honored by check', t => {
  for (const retired of ['observe', 'enforce']) {
    const f = fixture(t);
    f.runtime.execution.advisor_reconciliation.mode = retired;
    f.saveRuntime();
    f.lifecycle();
    saveLedger(f.root, f.ledger);
    let result = null;
    try { result = run(['check', ...f.args]); } catch (error) { result = { threw: error.message }; }
    assert(result.threw || (result.status !== 'pass' && result.mode !== retired),
      `${retired} must be refused, not evaluated as an enrolled mode: ${JSON.stringify(result)}`);
  }
});

test('review cycle must advance beyond dispatch snapshot', t => {
  const f = fixture(t);
  f.lifecycle(1);
  saveLedger(f.root, f.ledger);
  assert.throws(() => run(['reconcile', ...f.args]), /review_cycle_not_advanced/);
  assert.equal(loadLedger(f.root, f.workflowId).pending_review.state, 'pending');
});

test('failed/conflicted reviewer cannot be acknowledged', t => {
  const f = fixture(t);
  f.lifecycle(0, { status: 'failed' });
  saveLedger(f.root, f.ledger);
  assert.throws(() => run(['reconcile', ...f.args]), /reviewer_completion_not_pending/);
  const g = fixture(t);
  g.lifecycle();
  g.lifecycle(0, { id: 'reviewer-2', parentToolCallId: 'tool-2' });
  saveLedger(g.root, g.ledger);
  assert.throws(() => run(['reconcile', ...g.args]), /reviewer_completion_not_pending/);
});

test('new reviewer redispatch even with identical report requires fresh receipt', t => {
  const f = fixture(t);
  f.lifecycle();
  saveLedger(f.root, f.ledger);
  run(['reconcile', ...f.args]);
  const first = loadLedger(f.root, f.workflowId).checkpoint.reconciliation.event_id;
  f.runtime.execution.review_cycle = 2;
  f.saveRuntime();
  const ledger = loadLedger(f.root, f.workflowId);
  recordReviewerLifecycle(ledger, 'CODE_REVIEW', { agent: 'code_reviewer', status: 'completed',
    id: 'reviewer-2', index: 0, parentToolCallId: 'tool-2',
    sessionFile: path.join(f.sessionRoot, 'reviewer-2.jsonl') }, 1);
  saveLedger(f.root, ledger);
  assert.notEqual(run(['check', ...f.args]).status, 'pass');
  assert.equal(run(['reconcile', ...f.args]).status, 'reconciled');
  const next = loadLedger(f.root, f.workflowId);
  assert.notEqual(next.checkpoint.reconciliation.event_id, first);
  assert.equal(next.pending_review.state, 'acknowledged');
});

test('material advisor concern must have an evidence-backed disposition', t => {
  const f = fixture(t, { advisor: 'enabled' });
  f.lifecycle();
  saveLedger(f.root, f.ledger);
  run(['reconcile', ...f.args]);
  const blocked = run(['check', ...f.args]);
  assert.equal(blocked.status, 'needs_resolution');
  assert.equal(blocked.outstanding.length, 1);
  const decisionPath = path.join(f.root, 'decision.json');
  fs.writeFileSync(decisionPath, JSON.stringify({ concern_id: blocked.outstanding[0],
    status: 'resolved', reason: 'Focused idempotency verification passed in test evidence',
    evidence_refs: [{ path: f.proofRef }] }));
  // The decision JSON is operator-supplied and untracked; it can be removed after the CLI processes it.
  assert.equal(run(['decide', ...f.args, '--decision', decisionPath]).status, 'resolved');
  fs.unlinkSync(decisionPath);
  assert.equal(run(['check', ...f.args]).status, 'pass');
});

test('known transcript drift and modified review evidence invalidate checkpoint without rescanning', t => {
  const f = fixture(t, { advisor: 'enabled' });
  f.lifecycle(); saveLedger(f.root, f.ledger);
  run(['reconcile', ...f.args]);
  fs.appendFileSync(path.join(f.sessionRoot, 'main', '__advisor.jsonl'), JSON.stringify(note('note-2')) + '\n');
  const before = fs.readFileSync(f.ledgerFile);
  assert.match(run(['check', ...f.args]).problems.join(','), /advisor_transcript_changed/);
  assert.deepEqual(fs.readFileSync(f.ledgerFile), before);
  fs.writeFileSync(path.join(f.root, f.reviewRef), '{"accepted":false}\n');
  assert.match(run(['check', ...f.args]).problems.join(','), /checkpoint_stale:review_sha256/);
});

test('workspace snapshot unavailable is not silently treated as an approved checkpoint', t => {
  const f = fixture(t);
  f.runtime.approval.approved_scope = ['.agents']; f.saveRuntime();
  f.lifecycle(); saveLedger(f.root, f.ledger);
  run(['reconcile', ...f.args]);
  const result = run(['check', ...f.args]);
  assert.equal(result.status, 'incomplete');
  assert(result.problems.includes('workspace_fingerprint_unavailable'));
});
