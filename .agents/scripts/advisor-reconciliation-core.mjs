/** Deterministic, observe-only advisor transcript collector. No workflow transitions. */
import fs from 'node:fs';
import path from 'node:path';
import { createHash } from 'node:crypto';

export const CONTRACT = 'advisor-reconciliation/v1';
const hash = data => createHash('sha256').update(data).digest('hex');
const safeId = id => typeof id === 'string' && /^[A-Za-z0-9_-]{1,80}$/.test(id);
const isObj = x => x !== null && typeof x === 'object' && !Array.isArray(x);
const adviceName = name => name === '__advisor.jsonl' || /^__advisor\.[A-Za-z0-9_-]+\.jsonl$/.test(name);

function within(base, candidate) {
  const rel = path.relative(base, candidate);
  return rel === '' || (rel !== '..' && !rel.startsWith(`..${path.sep}`) && !path.isAbsolute(rel));
}
function safeFile(base, relative) {
  if (typeof relative !== 'string' || !relative || path.isAbsolute(relative) || relative.includes('\\') || relative.split('/').some(p => !p || p === '.' || p === '..')) throw new Error('unsafe source path');
  const abs = path.resolve(base, relative);
  if (!within(base, abs)) throw new Error('source escapes sessions root');
  return abs;
}
function regular(file, root) {
  if (!fs.lstatSync(file).isFile()) throw new Error('not a regular file');
  if (!within(root, fs.realpathSync(file))) throw new Error('source escapes sessions root');
}
function writeAtomic(filename, object) {
  fs.mkdirSync(path.dirname(filename), { recursive: true });
  const tmp = `${filename}.${process.pid}.${Date.now()}.tmp`;
  try { fs.writeFileSync(tmp, JSON.stringify(object, null, 2) + '\n', { flag: 'wx', mode: 0o600 }); fs.renameSync(tmp, filename); }
  finally { if (fs.existsSync(tmp)) fs.unlinkSync(tmp); }
}
export function ledgerPath(root, workflowId) {
  if (!safeId(workflowId)) throw new Error('invalid workflow_id');
  return path.join(path.resolve(root), '.agents', 'orchestration', 'runtime', `${workflowId}-evidence`, 'advisor-concerns.json');
}
export function newLedger(workflowId) {
  if (!safeId(workflowId)) throw new Error('invalid workflow_id');
  return { contract: CONTRACT, workflow_id: workflowId, mode: 'observe', inventory: { attestation: 'unverified', sessions_root: null, expected_dispatch_ids: [], sessions: [] }, scan: { watermarks: {}, issues: [] }, concerns: [], checkpoint: { status: 'pending', review_ref: null, review_digest: null } };
}
export function loadLedger(root, workflowId) {
  const filename = ledgerPath(root, workflowId);
  if (!fs.existsSync(filename)) return newLedger(workflowId);
  const ledger = JSON.parse(fs.readFileSync(filename, 'utf8'));
  if (ledger.contract !== CONTRACT || ledger.workflow_id !== workflowId || ledger.mode !== 'observe' || !isObj(ledger.inventory) || !isObj(ledger.scan) || !Array.isArray(ledger.concerns)) throw new Error('invalid ledger');
  return ledger;
}
export function saveLedger(root, ledger) { writeAtomic(ledgerPath(root, ledger.workflow_id), ledger); }

/** Manual import cannot attest real task lineage or advisor settlement. */
export function registerInventory(ledger, manifest) {
  if (!isObj(manifest) || typeof manifest.sessions_root !== 'string' || !path.isAbsolute(manifest.sessions_root) || !Array.isArray(manifest.sessions) || !Array.isArray(manifest.expected_dispatch_ids)) throw new Error('invalid inventory manifest');
  const root = fs.realpathSync(manifest.sessions_root);
  const ids = new Set(); const dispatches = new Set();
  const sessions = manifest.sessions.map(item => {
    if (!isObj(item) || !safeId(item.session_id) || ids.has(item.session_id) || !['main', 'sub'].includes(item.kind) || !['enabled', 'disabled', 'unknown'].includes(item.advisor_state) || typeof item.session_file !== 'string' || !item.session_file.endsWith('.jsonl')) throw new Error('invalid session binding');
    safeFile(root, item.session_file);
    if (item.kind === 'sub' && (!safeId(item.dispatch_id) || dispatches.has(item.dispatch_id))) throw new Error('invalid child dispatch');
    ids.add(item.session_id);
    if (item.kind === 'sub') dispatches.add(item.dispatch_id);
    return { session_id: item.session_id, kind: item.kind, role: String(item.role || item.kind), dispatch_id: item.kind === 'sub' ? item.dispatch_id : null, session_file: item.session_file, advisor_state: item.advisor_state, settlement: 'unknown' };
  });
  if (sessions.filter(s => s.kind === 'main').length !== 1) throw new Error('exactly one main session required');
  const expected = manifest.expected_dispatch_ids;
  if (expected.some(id => !safeId(id)) || new Set(expected).size !== expected.length) throw new Error('invalid expected dispatch IDs');
  ledger.inventory = { attestation: 'unverified', sessions_root: root, expected_dispatch_ids: [...expected], sessions };
  ledger.scan.issues = [];
  ledger.checkpoint = { status: 'pending', review_ref: null, review_digest: null };
  return ledger;
}

function parseNote(text) {
  const field = label => {
    const line = text.split(/\r?\n/).find(x => x.includes(`**${label}:**`));
    return line ? line.slice(line.indexOf(`**${label}:**`) + label.length + 5).trim() : '';
  };
  return { target: field('Target'), issue: field('Issue') || text.trim().slice(0, 300), evidence: field('Evidence'), impact: field('Impact'), action: field('Action') };
}
export function extractAdvise(entry, sourceKey) {
  if (entry?.type !== 'message' || entry.message?.role !== 'assistant' || !Array.isArray(entry.message.content)) return [];
  const output = [];
  entry.message.content.forEach((part, index) => {
    if (part?.type !== 'toolCall' || part.name !== 'advise') return;
    let args = part.arguments;
    if (typeof args === 'string') { try { args = JSON.parse(args); } catch { throw new Error('malformed advise arguments'); } }
    if (!isObj(args) || typeof args.note !== 'string' || !args.note.trim() || (args.severity !== undefined && !['nit', 'concern', 'blocker'].includes(args.severity))) throw new Error('invalid advise payload');
    const note = args.note.trim(); const severity = args.severity || 'nit';
    const recordKey = `${sourceKey}:${entry.id || 'no-entry-id'}:${part.id || index}`;
    const parsed = parseNote(note);
    output.push({ id: `AC-${hash(recordKey).slice(0, 16)}`, fingerprint: hash(note.replace(/\s+/g, ' ')), severity, note, ...parsed, source: { record_key: recordKey, delivery: 'unknown' } });
  });
  return output;
}
function mergeNote(ledger, note) {
  let concern = ledger.concerns.find(x => x.fingerprint === note.fingerprint);
  if (!concern) {
    ledger.concerns.push({ id: note.id, fingerprint: note.fingerprint, severity: note.severity, note: note.note, target: note.target, issue: note.issue, evidence: note.evidence, impact: note.impact, action: note.action, source_refs: [note.source], status: 'open', resolution: null });
    return;
  }
  if (!concern.source_refs.some(x => x.record_key === note.source.record_key)) concern.source_refs.push(note.source);
  const order = { nit: 1, concern: 2, blocker: 3 };
  if (order[note.severity] > order[concern.severity]) { concern.severity = note.severity; concern.status = 'open'; concern.resolution = null; }
}
function scanFile(ledger, root, file, key, problems) {
  try {
    regular(file, root);
    const bytes = fs.readFileSync(file);
    const old = ledger.scan.watermarks[key];
    const offset = old?.offset || 0;
    if (offset > bytes.length || (old && hash(bytes.subarray(0, offset)) !== old.prefix_sha256)) { problems.push(`${key}: truncated_or_rewritten`); return; }
    const tail = bytes.subarray(offset);
    const lastEnd = tail.lastIndexOf(10);
    if (lastEnd < 0 && tail.length) { problems.push(`${key}: incomplete_tail`); return; }
    const chunk = lastEnd >= 0 ? tail.subarray(0, lastEnd + 1).toString('utf8') : '';
    const lines = chunk.split('\n');
    let cursor = offset;
    for (const line of lines) {
      if (!line) { cursor++; continue; }
      try {
        const entry = JSON.parse(line);
        for (const note of extractAdvise(entry, key)) mergeNote(ledger, note);
      } catch { problems.push(`${key}: malformed_record_at_${cursor}`); return; }
      cursor += Buffer.byteLength(line) + 1;
    }
    const consumed = offset + (lastEnd >= 0 ? lastEnd + 1 : 0);
    ledger.scan.watermarks[key] = { offset: consumed, prefix_sha256: hash(bytes.subarray(0, consumed)) };
    if (consumed !== bytes.length) problems.push(`${key}: incomplete_tail`);
  } catch (e) { problems.push(`${key}: ${e.code || e.message}`); }
}
export function collect(ledger) {
  const inv = ledger.inventory; const problems = [];
  if (!inv.sessions_root || !Array.isArray(inv.sessions) || !Array.isArray(inv.expected_dispatch_ids)) { problems.push('inventory_not_registered'); ledger.scan.issues = problems; return ledger; }
  let root;
  try { root = fs.realpathSync(inv.sessions_root); } catch { problems.push('sessions_root_missing'); ledger.scan.issues = problems; return ledger; }
  const dispatched = new Set(inv.sessions.filter(x => x.kind === 'sub').map(x => x.dispatch_id));
  for (const id of inv.expected_dispatch_ids) if (!dispatched.has(id)) problems.push(`missing_dispatch:${id}`);
  for (const session of inv.sessions) {
    if (session.advisor_state === 'disabled') continue;
    if (session.advisor_state !== 'enabled') { problems.push(`advisor_state_unknown:${session.session_id}`); continue; }
    try {
      const file = safeFile(root, session.session_file); regular(file, root);
      const dir = file.slice(0, -'.jsonl'.length);
      if (!within(root, fs.realpathSync(dir))) throw new Error('unsafe session directory');
      const candidates = fs.readdirSync(dir).filter(adviceName).sort();
      if (!candidates.length) { problems.push(`missing_advisor_transcript:${session.session_id}`); continue; }
      for (const name of candidates) scanFile(ledger, root, path.join(dir, name), `${session.session_id}/${name}`, problems);
    } catch (e) { problems.push(`${session.session_id}: ${e.code || e.message}`); }
  }
  ledger.scan.issues = problems;
  ledger.checkpoint.status = 'pending';
  return ledger;
}

/** Deliberately never returns PASS in Batch A: inventory and settlement are unverified. */
export function assess(ledger) {
  const problems = [...(ledger.scan.issues || [])];
  if (ledger.inventory.attestation !== 'verified') problems.push('session_lineage_unverified');
  if (!ledger.inventory.sessions?.length) problems.push('session_inventory_empty');
  for (const session of ledger.inventory.sessions || []) if (session.advisor_state === 'enabled' && session.settlement !== 'verified') problems.push(`advisor_settlement_unverified:${session.session_id}`);
  if (problems.length) return { status: 'incomplete', problems, outstanding: ledger.concerns.filter(x => ['concern','blocker'].includes(x.severity) && !['resolved','invalid','superseded','deferred'].includes(x.status)).map(x => x.id) };
  return { status: 'needs_resolution', problems: ['batch_a_cannot_certify_pass'], outstanding: ledger.concerns.filter(x => x.status === 'open').map(x => x.id) };
}
/** Hook needs an explicit main-session binding, never guesses from timestamps/names. */
export function findBoundLedger(root, mainSessionFile) {
  if (!mainSessionFile) return null;
  const runtimeDir = path.join(root, '.agents', 'orchestration', 'runtime');
  if (!fs.existsSync(runtimeDir)) return null;
  for (const name of fs.readdirSync(runtimeDir)) {
    if (!/^[A-Za-z0-9_-]+-evidence$/.test(name)) continue;
    const workflowId = name.slice(0, -'-evidence'.length);
    const file = ledgerPath(root, workflowId);
    if (!fs.existsSync(file)) continue;
    try {
      const ledger = loadLedger(root, workflowId);
      const main = ledger.inventory.sessions.find(s => s.kind === 'main');
      if (!main) continue;
      const abs = path.resolve(ledger.inventory.sessions_root, main.session_file);
      if (abs === path.resolve(mainSessionFile)) return ledger;
    } catch { /* invalid ledger is not a valid session binding */ }
  }
  return null;
}