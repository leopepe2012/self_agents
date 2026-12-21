import assert from 'node:assert/strict';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { test } from 'node:test';
import { assess, collect, extractAdvise, loadLedger, newLedger, registerInventory, saveLedger } from '../scripts/advisor-reconciliation-core.mjs';

function fixture() {
  const root = fs.mkdtempSync(path.join(os.tmpdir(), 'advisor-reconcile-'));
  const sessions = path.join(root, 'sessions');
  fs.mkdirSync(sessions);
  const main = path.join(sessions, 'main.jsonl');
  fs.writeFileSync(main, '{"type":"session","id":"main"}\n');
  fs.mkdirSync(path.join(sessions, 'main'));
  const ledger = newLedger('WF_01');
  const register = (sources, expected = []) => registerInventory(ledger, { sessions_root: sessions, expected_dispatch_ids: expected, sessions: sources });
  const mainSource = { session_id: 'main_1', kind: 'main', role: 'main', session_file: 'main.jsonl', advisor_state: 'enabled' };
  const addAdvisor = (file = '__advisor.engineeringguard.jsonl', records = []) => fs.writeFileSync(path.join(sessions, 'main', file), records.map(x => JSON.stringify(x)).join('\n') + '\n');
  return { root, sessions, main, ledger, register, mainSource, addAdvisor };
}
const note = (id, text, severity = 'concern') => ({ type: 'message', id, message: { role: 'assistant', content: [{ type: 'toolCall', id: `call_${id}`, name: 'advise', arguments: { severity, note: text } }] } });
const NOTE = '### 1. Idempotency\n🎯 **Target:** PaymentService.confirm\n⚠️ **Issue:** Duplicate callback is not guarded\n🔎 **Evidence:** observed | duplicate event is allowed\n💥 **Impact:** duplicate ledger entry\n🛠️ **Action:** check idempotency key';

test('extracts native assistant advise with structured fields and severity', () => {
  const result = extractAdvise(note('m1', NOTE, 'blocker'), 's/__advisor.jsonl');
  assert.equal(result.length, 1);
  assert.equal(result[0].target, 'PaymentService.confirm');
  assert.equal(result[0].issue, 'Duplicate callback is not guarded');
  assert.equal(result[0].severity, 'blocker');
  assert.equal(result[0].source.delivery, 'unknown');
});
test('incremental scan is idempotent, exact duplicates preserve provenance', t => {
  const f = fixture(); t.after(() => fs.rmSync(f.root, { recursive: true, force: true }));
  f.register([f.mainSource]); f.addAdvisor(undefined, [note('m1', NOTE)]);
  collect(f.ledger); collect(f.ledger);
  assert.equal(f.ledger.concerns.length, 1);
  assert.equal(f.ledger.concerns[0].source_refs.length, 1);
  const file = path.join(f.sessions, 'main', '__advisor.engineeringguard.jsonl');
  fs.appendFileSync(file, JSON.stringify(note('m2', NOTE, 'blocker')) + '\n');
  collect(f.ledger);
  assert.equal(f.ledger.concerns.length, 1);
  assert.equal(f.ledger.concerns[0].source_refs.length, 2);
  assert.equal(f.ledger.concerns[0].severity, 'blocker');
  assert.equal(f.ledger.concerns[0].status, 'open');
});
test('missing redispatch cannot produce complete coverage', t => {
  const f = fixture(); t.after(() => fs.rmSync(f.root, { recursive: true, force: true }));
  f.register([f.mainSource], ['impl_1']); f.addAdvisor(undefined, []); collect(f.ledger);
  assert.match(assess(f.ledger).problems.join(' '), /missing_dispatch:impl_1/);
});
test('unknown advisor status is incomplete, disabled is not missing transcript', t => {
  const f = fixture(); t.after(() => fs.rmSync(f.root, { recursive: true, force: true }));
  f.register([{ ...f.mainSource, advisor_state: 'disabled' }]); collect(f.ledger);
  assert.doesNotMatch(assess(f.ledger).problems.join(' '), /missing_advisor_transcript/);
  f.register([{ ...f.mainSource, advisor_state: 'unknown' }]); collect(f.ledger);
  assert.match(assess(f.ledger).problems.join(' '), /advisor_state_unknown/);
});
test('missing and malformed advisor files remain incomplete', t => {
  const f = fixture(); t.after(() => fs.rmSync(f.root, { recursive: true, force: true }));
  f.register([f.mainSource]); collect(f.ledger);
  assert.match(assess(f.ledger).problems.join(' '), /missing_advisor_transcript/);
  f.addAdvisor(undefined, [note('m1', NOTE)]);
  fs.appendFileSync(path.join(f.sessions, 'main', '__advisor.engineeringguard.jsonl'), '{bad}\n');
  collect(f.ledger);
  assert.match(assess(f.ledger).problems.join(' '), /malformed_record/);
});
test('incomplete trailing line does not advance cursor', t => {
  const f = fixture(); t.after(() => fs.rmSync(f.root, { recursive: true, force: true }));
  f.register([f.mainSource]); f.addAdvisor(undefined, [note('m1', NOTE)]); collect(f.ledger);
  const key = 'main_1/__advisor.engineeringguard.jsonl';
  const before = f.ledger.scan.watermarks[key].offset;
  const file = path.join(f.sessions, 'main', '__advisor.engineeringguard.jsonl');
  fs.appendFileSync(file, JSON.stringify(note('m2', NOTE)).slice(0, 50));
  collect(f.ledger);
  assert.equal(f.ledger.scan.watermarks[key].offset, before);
  assert.match(assess(f.ledger).problems.join(' '), /incomplete_tail/);
});
test('rewritten and truncated prefix detected, no silent rescan', t => {
  const f = fixture(); t.after(() => fs.rmSync(f.root, { recursive: true, force: true }));
  f.register([f.mainSource]); f.addAdvisor(undefined, [note('m1', NOTE)]); collect(f.ledger);
  fs.writeFileSync(path.join(f.sessions, 'main', '__advisor.engineeringguard.jsonl'), JSON.stringify(note('m2', 'different')) + '\n');
  collect(f.ledger);
  assert.match(assess(f.ledger).problems.join(' '), /truncated_or_rewritten/);
});
test('rejects traversal, duplicate dispatch, and unverified lineage even without notes', t => {
  const f = fixture(); t.after(() => fs.rmSync(f.root, { recursive: true, force: true }));
  assert.throws(() => f.register([{ ...f.mainSource, session_file: '../escape.jsonl' }]), /unsafe source path/);
  f.register([{ ...f.mainSource, advisor_state: 'disabled' }]); collect(f.ledger);
  assert.equal(assess(f.ledger).status, 'incomplete');
  assert.match(assess(f.ledger).problems.join(' '), /session_lineage_unverified/);
});
test('persistent ledger survives restart by workflow lookup', t => {
  const f = fixture(); t.after(() => fs.rmSync(f.root, { recursive: true, force: true }));
  f.register([f.mainSource]); f.addAdvisor(undefined, [note('m1', NOTE)]);
  collect(f.ledger); saveLedger(f.root, f.ledger);
  // P2-T1: a ledger is a checkpoint ledger from creation through restart; no observe mode remains.
  assert.equal(f.ledger.mode, 'checkpoint');
  const reloaded = loadLedger(f.root, 'WF_01');
  assert.equal(reloaded.mode, 'checkpoint');
  assert.equal(reloaded.workflow_id, 'WF_01');
  assert.equal(reloaded.concerns.length, 1);
  assert.equal(reloaded.inventory.sessions[0].session_file, 'main.jsonl');
});
test('malformed advise arguments cannot yield clean status', t => {
  const f = fixture(); t.after(() => fs.rmSync(f.root, { recursive: true, force: true }));
  f.register([f.mainSource]); f.addAdvisor(undefined, [{ type: 'message', id: 'bad', message: { role: 'assistant', content: [{ type: 'toolCall', name: 'advise', arguments: '{oops' }] } }]);
  collect(f.ledger);
  assert.match(assess(f.ledger).problems.join(' '), /malformed_record/);
});