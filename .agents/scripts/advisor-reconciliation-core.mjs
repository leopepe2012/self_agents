/** Deterministic, observe-only advisor transcript collector. No workflow transitions. */
import fs from 'node:fs';
import path from 'node:path';
import { createHash } from 'node:crypto';
import { associationSelected, bindingIdentity, digest, physical, sessionIdentity, selectionHead, publishSelection, reserveBinding, detachedHolds } from './advisor-session.mjs';

export const CONTRACT = 'advisor-reconciliation/v1';
const ledgerVersions = new WeakMap(); // optimistic write token, not serialized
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
  if(!within(root,file)) throw new Error('source escapes sessions root');
  let at=root;
  const parts=path.relative(root,file).split(path.sep);
  for(const [index,part] of parts.entries()) {
    at=path.join(at,part);
    const st=fs.lstatSync(at);
    if(st.isSymbolicLink() || (index===parts.length-1?!st.isFile():!st.isDirectory()))
      throw new Error('unsafe source entry');
  }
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
function validLedger(ledger, workflowId) {
  if(!isObj(ledger) || ledger.contract!==CONTRACT || ledger.workflow_id!==workflowId || ledger.mode!=='observe' ||
      !isObj(ledger.inventory) || !Array.isArray(ledger.inventory.sessions) ||
      !Array.isArray(ledger.inventory.expected_dispatch_ids) ||
      ledger.inventory.expected_dispatch_ids.some(id=>!safeId(id)) ||
      !isObj(ledger.scan) || !isObj(ledger.scan.watermarks) || !Array.isArray(ledger.scan.issues) ||
      ledger.scan.issues.some(p=>typeof p!=='string') || !Array.isArray(ledger.concerns) || !isObj(ledger.checkpoint))
    return false;
  if(ledger.inventory.sessions.some(s=>!isObj(s) || !safeId(s.session_id) ||
      !['main','sub'].includes(s.kind) || typeof s.session_file!=='string' ||
      !['enabled','disabled','unknown'].includes(s.advisor_state))) return false;
  if(ledger.concerns.some(c=>!isObj(c) || !safeId(c.id) ||
      !['nit','concern','blocker'].includes(c.severity) ||
      !['open','needs_evidence','resolved','invalid','superseded','deferred','suppressed','informational'].includes(c.status) ||
      !Array.isArray(c.source_refs) || c.source_refs.some(s=>!isObj(s)||typeof s.record_key!=='string') ||
      (c.resolution!==null && c.resolution!==undefined && !isObj(c.resolution)))) return false;
  if(ledger.pending_review!=null && (!isObj(ledger.pending_review) ||
      !['pending','acknowledged','failed','conflict'].includes(ledger.pending_review.state) ||
      !/^[a-f0-9]{64}$/.test(ledger.pending_review.invocation_key??''))) return false;
  if(Object.values(ledger.scan.watermarks).some(w=>!isObj(w)||!Number.isSafeInteger(w.offset)||w.offset<0||
      !/^[a-f0-9]{64}$/.test(w.prefix_sha256??''))) return false;
  if(ledger.inventory.native_gaps!==undefined && (!Array.isArray(ledger.inventory.native_gaps) ||
      ledger.inventory.native_gaps.some(g=>typeof g!=='string'))) return false;
  for(const c of ledger.concerns) {
    if(c.fingerprint!==undefined && !/^[a-f0-9]{64}$/.test(c.fingerprint)) return false;
    const refs=c.resolution?.evidence_refs;
    if(refs!==undefined && (!Array.isArray(refs)||refs.some(r=>!isObj(r)||typeof r.path!=='string'||
        !/^[a-f0-9]{64}$/.test(r.sha256??'')))) return false;
  }
  for(const record of [ledger.checkpoint,ledger.pending_review].filter(Boolean)) {
    if(record.review_sha256!=null && !/^[a-f0-9]{64}$/.test(record.review_sha256)) return false;
    if(record.review_ref!=null && (typeof record.review_ref!=='string' ||
        !record.review_ref.startsWith(`.agents/orchestration/runtime/${workflowId}-evidence/`) ||
        record.review_ref.includes('\\') || record.review_ref.split('/').some(s=>s==='.'||s==='..'))) return false;
  }
  return true;
}
export function loadLedger(root, workflowId) {
  const filename = ledgerPath(root, workflowId);
  if (!fs.existsSync(filename)) { const fresh = newLedger(workflowId); ledgerVersions.set(fresh, null); return fresh; }
  regular(filename, fs.realpathSync(root));
  if (fs.lstatSync(filename).isSymbolicLink()) throw new Error('unsafe ledger');
  const raw = fs.readFileSync(filename);
  const ledger = JSON.parse(raw);
  if (!validLedger(ledger,workflowId)) throw new Error('invalid ledger');
  ledgerVersions.set(ledger, hash(raw));
  return ledger;
}
export function saveLedger(root, ledger) {
  const filename = ledgerPath(root, ledger.workflow_id);
  fs.mkdirSync(path.dirname(filename), { recursive: true });
  // Lock covers compare-and-replace: concurrent CLI and session_stop cannot silently overwrite one another.
  // Refuse a stale writer. The next checkpoint/collect can reload and retry; never fabricate a clean result.
  const lock = `${filename}.lock`;
  const fd = fs.openSync(lock, 'wx', 0o600);
  try {
    const current = fs.existsSync(filename) ? hash(fs.readFileSync(filename)) : null;
    const expected = ledgerVersions.get(ledger);
    if (expected !== undefined && expected !== current || expected === undefined && current !== null)
      throw new Error('concurrent_ledger_update: reload and retry');
    writeAtomic(filename, ledger);
    ledgerVersions.set(ledger, hash(fs.readFileSync(filename)));
  } finally { fs.closeSync(fd); fs.unlinkSync(lock); }
}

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
  if (!concern.source_refs.some(x => x.record_key === note.source.record_key)) {
    concern.source_refs.push(note.source);
    if (concern.resolution) { concern.resolution.needs_revalidation = true; concern.status = 'needs_evidence'; }
  }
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
/** F3: refresh only an UNKNOWN session when a real advisor transcript has
 * materialized since bootstrap/lifecycle. Absence never means disabled.
 * Regular canonical source checks continue to happen in collect(). */
export function refreshObservedAdvisorStates(ledger) {
  const inv = ledger.inventory;
  if (!inv?.sessions_root || !Array.isArray(inv.sessions)) return 0;
  let refreshed = 0;
  for (const session of inv.sessions) {
    if (session.advisor_state !== 'unknown') continue;
    try {
      const base = fs.realpathSync(session.source_root || inv.sessions_root);
      if (session.source_root && (!path.isAbsolute(session.source_root) ||
          !fs.lstatSync(session.source_root).isDirectory())) continue;
      const file = safeFile(base, session.session_file);
      regular(file, base);
      if (!file.endsWith('.jsonl')) continue;
      const dir = file.slice(0, -'.jsonl'.length);
      if (!fs.existsSync(dir) || !fs.lstatSync(dir).isDirectory() ||
          !within(base, fs.realpathSync(dir))) continue;
      if (fs.readdirSync(dir).some(adviceName)) {
        session.advisor_state = 'enabled';
        refreshed++;
      }
    } catch { /* collect() retains unknown and reports a source problem. */ }
  }
  return refreshed;
}

export function collect(ledger, { refreshAdvisorState = false } = {}) {
  if (refreshAdvisorState) refreshObservedAdvisorStates(ledger);
  const inv = ledger.inventory; const problems = [...(inv.native_gaps || [])];
  if (!inv.sessions_root || !Array.isArray(inv.sessions) || !Array.isArray(inv.expected_dispatch_ids)) { problems.push('inventory_not_registered'); ledger.scan.issues = problems; return ledger; }
  let root;
  try { root = fs.realpathSync(inv.sessions_root); } catch { problems.push('sessions_root_missing'); ledger.scan.issues = problems; return ledger; }
  const dispatched = new Set(inv.sessions.filter(x => x.kind === 'sub')
    .flatMap(x => Array.isArray(x.dispatch_ids) ? x.dispatch_ids : [x.dispatch_id]));
  for (const id of inv.expected_dispatch_ids) if (!dispatched.has(id)) problems.push(`missing_dispatch:${id}`);
  for (const session of inv.sessions) {
    if (session.advisor_state === 'disabled') continue;
    if (session.advisor_state !== 'enabled') { problems.push(`advisor_state_unknown:${session.session_id}`); continue; }
    try {
      // Native child artifacts can be outside the main OMP sessions directory.
      // Each source_root came from a correlated native lifecycle event, not an LLM manifest.
      const sourceRoot = session.source_root ? fs.realpathSync(session.source_root) : root;
      if (session.source_root && (!path.isAbsolute(session.source_root) ||
          !fs.lstatSync(session.source_root).isDirectory()))
        throw new Error('unsafe_native_session_root');
      const file = safeFile(sourceRoot, session.session_file); regular(file, sourceRoot);
      const dir = file.slice(0, -'.jsonl'.length);
      if (!within(sourceRoot, fs.realpathSync(dir))) throw new Error('unsafe session directory');
      const candidates = fs.readdirSync(dir).filter(adviceName).sort();
      if (!candidates.length) { problems.push(`missing_advisor_transcript:${session.session_id}`); continue; }
      for (const name of candidates) scanFile(ledger, sourceRoot, path.join(dir, name), `${session.session_id}/${name}`, problems);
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
/** Discovery preserves invalid-source diagnostics separately from positive matches.
 * Historical readers opt out of selection filtering; terminal ledgers stay discoverable. */
export function discoverSessionLedgers(root, sessionFile, { childId = null, active = false } = {}) {
  const matches = [], diagnostics = [];
  const runtimeDir = path.join(root, '.agents', 'orchestration', 'runtime');
  if (!fs.existsSync(runtimeDir)) return { matches, diagnostics };
  const actual = physical(sessionFile);
  const session = sessionIdentity(root, sessionFile).session_sha256;
  for (const name of fs.readdirSync(runtimeDir).sort()) {
    if (!/^[A-Za-z0-9_-]+-evidence$/.test(name)) continue;
    const workflowId = name.slice(0, -'-evidence'.length), file = ledgerPath(root, workflowId);
    if (!fs.existsSync(file)) continue;
    try {
      const ledger = loadLedger(root, workflowId);
      const candidates = ledger.inventory.sessions.filter(s => childId
        ? s.kind === 'sub' && s.agent_id === childId : s.kind === 'main');
      const matched = candidates.some(s => {
        const base = s.source_root || ledger.inventory.sessions_root;
        if (typeof base !== 'string' || !path.isAbsolute(base)) throw Error('unsafe_session_root');
        const source = safeFile(fs.realpathSync(base), s.session_file);
        regular(source, fs.realpathSync(base));
        return physical(source) === actual;
      });
      if (!matched) continue;
      if (active && !childId && !associationSelected(root, session, workflowId, bindingIdentity('advisor', workflowId, session))) continue;
      matches.push(ledger);
    } catch {
      // Do not disclose parser text or infer ownership from a corrupt source.
      diagnostics.push({ category: 'D5b', reason: 'ledger_unreadable_or_invalid', evidence: {
        ref: `.agents/orchestration/runtime/${workflowId}-evidence/advisor-concerns.json`,
        sha256: (() => { try { return digest(fs.readFileSync(file)); } catch { return 'unavailable'; } })()
      } });
    }
  }
  return { matches, diagnostics };
}
export function findBoundLedger(root, mainSessionFile, { active = false } = {}) {
  if (!mainSessionFile) return null;
  const { matches } = discoverSessionLedgers(root, mainSessionFile, { active });
  if (matches.length > 1) throw Error('ambiguous_main_session_binding');
  return matches[0] ?? null;
}

/** Batch B: review-bound, conservative checkpoint support. No attestation or transition permission. */
function checkedRef(root, relative) {
  if (typeof relative !== 'string' || !relative.startsWith('.agents/orchestration/runtime/') || relative.includes('\\')) throw new Error('expected workflow-local artifact reference');
  const abs = safeFile(path.resolve(root), relative);
  regular(abs, path.resolve(root));
  return abs;
}
function sameEvidenceRoot(workflowId, relative) {
  return typeof relative === 'string' && relative.startsWith(`.agents/orchestration/runtime/${workflowId}-evidence/`);
}
export function loadWorkflowRuntime(root, workflowId) {
  if (!safeId(workflowId)) throw new Error('invalid workflow_id');
  const filename = path.join(path.resolve(root), '.agents', 'orchestration', 'runtime', `${workflowId}.json`);
  regular(filename, path.resolve(root));
  const runtime = JSON.parse(fs.readFileSync(filename, 'utf8'));
  if (!isObj(runtime) || runtime.workflow_id !== workflowId || typeof runtime.workflow_name !== 'string') throw new Error('workflow runtime identity mismatch');
  return runtime;
}
function reviewSlot(state) {
  switch (state) {
    case 'CODE_REVIEW': case 'DIFF_REVIEW': return 'review_report';
    case 'RE_REVIEW': return 're_review_report';
    default: throw new Error('runtime is not in a review state');
  }
}
function evidenceIdentity(root, workflowId, reference, readEvidence = null) {
  if (reference === null || reference === undefined) return null;
  if (typeof reference !== 'string') return { inline_sha256: hash(JSON.stringify(reference)) };
  if (!sameEvidenceRoot(workflowId, reference)) return { reference, identity: 'unverified' };
  try { return { reference, sha256: hash(readEvidence ? readEvidence(reference) : fs.readFileSync(checkedRef(root, reference))) }; }
  catch { return { reference, identity: 'missing_or_unsafe' }; }
}
function reviewInputs(root, runtime, slot, state, readEvidence = null) {
  const artifacts = runtime.artifacts || {};
  const reviewRef = artifacts[slot];
  if (!sameEvidenceRoot(runtime.workflow_id, reviewRef)) throw new Error(`artifacts.${slot} must be a workflow-local evidence path`);
  const reviewSha256 = hash(readEvidence ? readEvidence(reviewRef) : fs.readFileSync(checkedRef(root, reviewRef)));
  const evidence = ['implementation_report', 'remediation_report', 'test_report', 'test_execution_plan', 'compile_validation'].map(k => [k, evidenceIdentity(root, runtime.workflow_id, artifacts[k], readEvidence)]);
  return {
    review_state: state,
    review_cycle: runtime.execution?.review_cycle,
    review_ref: reviewRef,
    review_sha256: reviewSha256,
    approval_digest: hash(JSON.stringify(runtime.approval || {})),
    testing_digest: hash(JSON.stringify(runtime.testing || {})),
    evidence_digest: hash(JSON.stringify(evidence)),
    // No working-tree fingerprint / reliable OMP settlement yet: these are not a certified completion receipt.
    source_attestation: 'unverified'
  };
}
/** One persisted event per accepted reviewer result. The owner must advance review_cycle
 * on every separate code_reviewer completion, even if the report bytes are identical. */
export function reviewEventId(workflowId, bound) {
  if (!safeId(workflowId) || !Number.isSafeInteger(bound.review_cycle) || bound.review_cycle < 0 ||
      !['CODE_REVIEW', 'DIFF_REVIEW', 'RE_REVIEW'].includes(bound.review_state) ||
      typeof bound.review_ref !== 'string' || !/^[a-f0-9]{64}$/.test(bound.review_sha256)) {
    throw new Error('review event requires a valid workflow, cycle, state and report digest');
  }
  return hash(JSON.stringify([workflowId, bound.review_state, bound.review_cycle, bound.review_ref, bound.review_sha256]));
}
export function currentReviewEvent(root, runtime) {
  if (runtime?.status !== 'running') throw new Error('review must belong to active workflow');
  const bound = reviewInputs(root, runtime, reviewSlot(runtime.current_state), runtime.current_state);
  return { event_id: reviewEventId(runtime.workflow_id, bound), ...bound };
}
export function markAcceptedReview(root, ledger, runtime) {
  if (runtime.workflow_id !== ledger.workflow_id || runtime.status !== 'running') throw new Error('review must belong to active workflow');
  const slot = reviewSlot(runtime.current_state);
  const bound = reviewInputs(root, runtime, slot, runtime.current_state);
  const prior = ledger.checkpoint || {};
  const changed = prior.review_sha256 !== bound.review_sha256 || prior.review_cycle !== bound.review_cycle || prior.review_ref !== bound.review_ref || prior.evidence_digest !== bound.evidence_digest;
  ledger.checkpoint = { ...bound, status: 'pending', decision_digest: null };
  if (changed) for (const c of ledger.concerns) {
    // Keep historical dispositions and their evidence; do not automatically reuse them for a new review.
    if (c.resolution) c.resolution.needs_revalidation = true;
  }
  return { status: 'review_checkpoint_recorded', changed, ...bound };
}
export function reviewCheckpointIssues(root, ledger, runtime, readEvidence = null) {
  const cp = ledger.checkpoint;
  if (!cp?.review_ref || !cp?.review_sha256) return ['review_checkpoint_missing'];
  if (ledger.workflow_id !== runtime.workflow_id) return ['workflow_id_mismatch'];
  const expectedSlot = reviewSlot(cp.review_state);
  if (runtime.artifacts?.[expectedSlot] !== cp.review_ref) return ['review_artifact_ref_changed'];
  let current;
  try { current = reviewInputs(root, runtime, expectedSlot, cp.review_state, readEvidence); }
  catch (e) { return [`review_evidence_unavailable:${e.message}`]; }
  const fields = ['review_cycle', 'review_sha256', 'approval_digest', 'testing_digest', 'evidence_digest'];
  const issues = fields.filter(f => current[f] !== cp[f]).map(f => `checkpoint_stale:${f}`);
  for (const concern of ledger.concerns) {
    for (const ref of concern.resolution?.evidence_refs || []) {
      try {
        if (!sameEvidenceRoot(ledger.workflow_id, ref.path) || hash(readEvidence ? readEvidence(ref.path) : fs.readFileSync(checkedRef(root, ref.path))) !== ref.sha256)
          issues.push(`resolution_evidence_stale:${concern.id}`);
      } catch { issues.push(`resolution_evidence_unavailable:${concern.id}`); }
    }
  }
  return issues;
}

/** Registered dispatch/result records are *hints*, never complete root/child OMP ancestry. */
export function syncAcceptedDispatchHints(root, ledger, runtime) {
  if (runtime.workflow_id !== ledger.workflow_id) throw new Error('workflow identity mismatch');
  const rawItems = runtime.metadata?.raw_context?.agent_outputs;
  // result-contract/v1 is an optional hint. Native F2 inventory is not
  // made incomplete merely because a workflow has no accepted-result index.
  if (rawItems === undefined) {
    const expected = ledger.inventory.expected_dispatch_ids || [];
    ledger.inventory.dispatch_index = {
      origin: 'native_inventory_no_accepted_hints', exhaustive: false, gaps: []
    };
    return { new_dispatches: 0, expected_count: expected.length, gaps: [], exhaustive: false };
  }
  if (!Array.isArray(rawItems)) throw new Error('invalid runtime agent_outputs inventory');
  const items = rawItems;
  const expected = new Set(ledger.inventory.expected_dispatch_ids || []);
  const gaps = [];
  let discovered = 0;
  for (const item of items) {
    if (!isObj(item) || item.result_contract !== 'result-contract/v1') continue;
    // B2 candidates are provisional. Native inventory is independent; do not
    // promote an index hint into an accepted-dispatch hint before resolution.
    if (item.candidate) {
      const refs=runtime.execution?.project_knowledge?.boundary_history;
      let committed=false;
      try {
        for (const ref of Array.isArray(refs)?refs:[]) {
          if (!isObj(ref) || !sameEvidenceRoot(ledger.workflow_id,ref.ref)) throw new Error('invalid resolution pointer');
          const bytes=fs.readFileSync(checkedRef(root,ref.ref));
          if (hash(bytes)!==ref.sha256) throw new Error('resolution digest mismatch');
          const resolution=JSON.parse(bytes.toString('utf8'));
          if (resolution.contract==='knowledge-core-resolution/v2' &&
              resolution.workflow_id===ledger.workflow_id && resolution.dispatch_id===item.dispatch_id &&
              resolution.return_disposition==='accepted' &&
              resolution.result_candidate?.ref===item.candidate.ref &&
              resolution.result_candidate?.sha256===item.candidate.sha256) committed=true;
        }
      } catch { gaps.push('unreadable_b2_resolution_evidence'); continue; }
      if (!committed) continue;
    }
    if (!safeId(item.dispatch_id) || typeof item.acceptance_ref !== 'string' || typeof item.result_ref !== 'string' ||
        !sameEvidenceRoot(ledger.workflow_id, item.acceptance_ref) || !sameEvidenceRoot(ledger.workflow_id, item.result_ref)) {
      gaps.push('invalid_result_index'); continue;
    }
    try {
      const acceptance = JSON.parse(fs.readFileSync(checkedRef(root, item.acceptance_ref), 'utf8'));
      const result = JSON.parse(fs.readFileSync(checkedRef(root, item.result_ref), 'utf8'));
      if (result.dispatch_id !== item.dispatch_id || result.workflow_id !== ledger.workflow_id ||
          acceptance.schema?.outcome !== 'valid' || acceptance.dispatch_boundary?.outcome !== 'verified') {
        gaps.push(`invalid_accepted_dispatch:${item.dispatch_id}`); continue;
      }
      if (!expected.has(item.dispatch_id)) discovered++;
      expected.add(item.dispatch_id);
    } catch { gaps.push(`unreadable_dispatch_evidence:${item.dispatch_id}`); }
  }
  ledger.inventory.expected_dispatch_ids = [...expected];
  ledger.inventory.dispatch_index = { origin: 'accepted_result_contract_records_only', exhaustive: false, gaps };
  ledger.checkpoint.status = 'pending';
  return { new_dispatches: discovered, expected_count: expected.size, gaps, exhaustive: false };
}

/** Decision files must be persisted evidence, not trust in model claims. */
export function applyConcernDisposition(root, ledger, decision) {
  if (!isObj(decision) || !safeId(decision.concern_id) || typeof decision.reason !== 'string' || decision.reason.trim().length < 12) throw new Error('invalid concern decision');
  const concern = ledger.concerns.find(x => x.id === decision.concern_id);
  if (!concern) throw new Error('unknown concern ID');
  if (!ledger.checkpoint?.review_sha256) throw new Error('accepted review checkpoint required before disposition');
  const status = decision.status;
  if (!['open', 'needs_evidence', 'resolved', 'invalid', 'superseded', 'deferred', 'suppressed', 'informational'].includes(status)) throw new Error('invalid concern status');
  if (status === 'informational' && concern.severity !== 'nit') throw new Error('only nit may be informational');
  if (status === 'superseded') {
    if (decision.superseded_by === concern.id || !ledger.concerns.some(x => x.id === decision.superseded_by)) throw new Error('invalid supersession target');
    const visited = new Set([concern.id]);
    let target = decision.superseded_by;
    while (target) {
      if (visited.has(target)) throw new Error('supersession cycle');
      visited.add(target);
      const next = ledger.concerns.find(x => x.id === target);
      target = next?.status === 'superseded' ? next.resolution?.superseded_by : null;
    }
  }
  if (['deferred', 'suppressed'].includes(status) &&
      (typeof decision.owner !== 'string' || !decision.owner.trim() ||
       typeof decision.approval_ref !== 'string' || !decision.approval_ref.trim()))
    throw new Error(`${status} needs owner and approval evidence`);
  const refs = decision.evidence_refs || [];
  if (!Array.isArray(refs) || refs.length > 12) throw new Error('invalid evidence_refs');
  if (['resolved', 'invalid', 'deferred', 'suppressed'].includes(status) && !refs.length) throw new Error('evidence required');
  const evidence = refs.map(ref => {
    if (!isObj(ref) || !sameEvidenceRoot(ledger.workflow_id, ref.path)) throw new Error('evidence must be workflow-local');
    const sha256 = hash(fs.readFileSync(checkedRef(root, ref.path)));
    if (ref.sha256 && ref.sha256 !== sha256) throw new Error('evidence sha256 mismatch');
    return { path: ref.path, sha256 };
  });
  if (['deferred', 'suppressed'].includes(status) &&
      !evidence.some(x => x.path === decision.approval_ref))
    throw new Error('approval_ref must be included in evidence_refs');
  concern.status = status;
  concern.resolution = ['open','needs_evidence'].includes(status) ? null : {
    reason: decision.reason.trim(),
    owner: decision.owner || 'main',
    evidence_refs: evidence,
    review_sha256: ledger.checkpoint?.review_sha256 || null,
    related_finding_id: decision.related_finding_id || null,
    superseded_by: status === 'superseded' ? decision.superseded_by : null,
    approval_ref: ['deferred', 'suppressed'].includes(status) ? decision.approval_ref : null,
    needs_revalidation: false,
    // No automated semantic confirmation and no self-asserted user approval.
    verification: 'orchestrator_decision_recorded'
  };
  ledger.checkpoint.status = 'pending';
  return { id: concern.id, status, evidence_count: evidence.length, verification: concern.resolution?.verification || null };
}
export function unresolvedConcerns(ledger) {
  const verifiedDisposition = (c, seen = new Set()) => {
    if (seen.has(c.id)) return false;
    seen.add(c.id);
    if (['open', 'needs_evidence'].includes(c.status) || !c.resolution) return false;
    if (c.resolution.needs_revalidation || c.resolution.review_sha256 !== ledger.checkpoint?.review_sha256) return false;
    if (c.status === 'superseded') {
      const target = ledger.concerns.find(x => x.id === c.resolution.superseded_by);
      return Boolean(target && verifiedDisposition(target, seen));
    }
    if (c.status === 'suppressed') {
      return Boolean(c.resolution.owner && c.resolution.approval_ref &&
        c.resolution.evidence_refs?.some(ref => ref.path === c.resolution.approval_ref));
    }
    return ['resolved', 'invalid', 'deferred', 'informational'].includes(c.status);
  };
  return ledger.concerns.filter(c => ['concern', 'blocker'].includes(c.severity) && !verifiedDisposition(c));
}

/** V3.1 Stage 1: compact reviewer-event marker, not an advisor-coverage certificate. */
const REVIEW_STATES = new Set(['CODE_REVIEW', 'DIFF_REVIEW', 'RE_REVIEW']);
export function reviewerInvocationKey(workflowId, event) {
  if (!safeId(workflowId) || !isObj(event) || event.agent !== 'code_reviewer' ||
      !['completed', 'failed', 'aborted'].includes(event.status) ||
      typeof event.id !== 'string' || !event.id.trim() || event.id.length > 256 ||
      typeof event.parentToolCallId !== 'string' || !event.parentToolCallId.trim() || event.parentToolCallId.length > 256 ||
      !Number.isSafeInteger(event.index) || event.index < 0 ||
      typeof event.sessionFile !== 'string' || !event.sessionFile.trim() || event.sessionFile.length > 4096) {
    throw new Error('reviewer_invocation_identity_unknown');
  }
  return hash(JSON.stringify([workflowId, event.parentToolCallId, event.id, event.index, event.sessionFile]));
}

export function recordReviewerLifecycle(ledger, reviewState, event, dispatchCycle = null) {
  if (!REVIEW_STATES.has(reviewState)) throw new Error('review_state_unknown');
  const invocationKey = reviewerInvocationKey(ledger.workflow_id, event);
  const previous = ledger.pending_review;
  if (previous?.invocation_key === invocationKey) return { status: 'already_recorded', changed: false, invocation_key: invocationKey };
  if (previous?.state === 'pending' || previous?.state === 'conflict') {
    // Two distinct unacknowledged reviews cannot be represented safely by one latest marker.
    // Preserve the first invocation and make the ambiguity explicit instead of silently overwriting it.
    ledger.pending_review = { ...previous, state: 'conflict' };
    if (ledger.checkpoint?.reconciliation) ledger.checkpoint.reconciliation.invalidated = 'ambiguous_reviewer_completion';
    return { status: 'conflict', changed: previous.state !== 'conflict', invocation_key: invocationKey };
  }
  ledger.pending_review = {
    invocation_key: invocationKey,
    native_dispatch_id: nativeDispatchId(ledger.workflow_id,event.parentToolCallId,event.index,event.agent),
    native_child_id: event.id,
    native_call_sha256: hash(event.parentToolCallId),
    native_session_sha256: (()=>{try{return hash(fs.realpathSync(event.sessionFile));}catch{return null;}})(),
    review_state: reviewState,
    dispatch_cycle: Number.isSafeInteger(dispatchCycle) && dispatchCycle >= 0 ? dispatchCycle : null,
    state: event.status === 'completed' ? 'pending' : 'failed'
  };
  if (ledger.checkpoint?.reconciliation) ledger.checkpoint.reconciliation.invalidated = 'new_reviewer_completion';
  return { status: ledger.pending_review.state, changed: true, invocation_key: invocationKey };
}

/** V3.1 Stage 3: bind from a successful main-session write of the exact workflow runtime.
 * Never infer the workflow from timestamps, active-state counts, or a task prompt.
 * This binds the main only; child ancestry/advisor settlement remain unverified. */
export function bindCheckpointMainSession(root, workflowId, mainSessionFile, { automatic = false } = {}) {
  const runtime = loadWorkflowRuntime(root, workflowId);
  const config = runtime.execution?.advisor_reconciliation;
  if (config?.mode !== 'checkpoint') return { status: 'not_checkpoint' };
  if (runtime.status !== 'running') throw new Error('checkpoint_binding_requires_running_workflow');
  if (config.ledger_ref !== `.agents/orchestration/runtime/${workflowId}-evidence/advisor-concerns.json`)
    throw new Error('invalid_checkpoint_ledger_reference');
  if (typeof mainSessionFile !== 'string' || !path.isAbsolute(mainSessionFile))
    throw new Error('main_session_file_unavailable');
  // Check the extension on the physical spelling: a case alias must not defeat it.
  let sessionFile;
  try { sessionFile = physical(mainSessionFile); } catch { throw new Error('main_session_file_unavailable'); }
  if (!sessionFile.endsWith('.jsonl')) throw new Error('main_session_file_unavailable');
  if (!fs.lstatSync(mainSessionFile).isFile()) throw new Error('unsafe_main_session_file');
  const identity = sessionIdentity(root, sessionFile);
  const head = selectionHead(root, identity.session_sha256);
  if (automatic && head?.value.action === 'detach' && head.value.workflow_id === workflowId)
    return { status: 'detached', workflow_id: workflowId };
  const prior = findBoundLedger(root, sessionFile, { active: true });
  if (prior && prior.workflow_id !== workflowId) throw new Error('session_bound_to_other_workflow');
  const select = () => {
    const binding = { side: 'advisor', identity: bindingIdentity('advisor', workflowId, identity.session_sha256),
      evidence: { ref: config.ledger_ref, sha256: digest(fs.readFileSync(ledgerPath(root, workflowId))) } };
    const bindings = [...(head?.value.action === 'bind' && head.value.workflow_id === workflowId
      ? head.value.bindings.filter(b => b.side !== 'advisor') : []), binding];
    return publishSelection(root, sessionFile, workflowId, 'bind', bindings, head?.sha256 ?? null, { automatic });
  };
  if (prior) {
    if (!head || !head.value.bindings.some(b => b.side === 'advisor')) select();
    return { status: 'already_bound', workflow_id: workflowId };
  }
  if(detachedHolds(root).some(id=>id!==workflowId)) throw Error('detached_or_interrupted_worktree_requires_isolation');
  const ledger = loadLedger(root, workflowId);
  const historical = findBoundLedger(root, sessionFile);
  if (historical?.workflow_id === workflowId) {
    reserveBinding(root,sessionFile,workflowId,'advisor',head?.sha256??null);
    select();
    return { status: 'bound', workflow_id: workflowId };
  }
  if (ledger.inventory?.sessions?.length || ledger.pending_review)
    throw new Error('existing_inventory_requires_explicit_binding_review');
  reserveBinding(root,sessionFile,workflowId,'advisor',head?.sha256??null);
  const sessionsRoot = path.dirname(sessionFile);
  const sessionBase = path.basename(sessionFile);
  const transcriptDir = sessionFile.slice(0, -'.jsonl'.length);
  let advisorState = 'unknown';
  if (fs.existsSync(transcriptDir)) {
    if (!fs.lstatSync(transcriptDir).isDirectory() ||
        !within(sessionsRoot, fs.realpathSync(transcriptDir)))
      throw new Error('unsafe_advisor_directory');
    if (fs.readdirSync(transcriptDir).some(adviceName)) advisorState = 'enabled';
  }
  registerInventory(ledger, {
    sessions_root: sessionsRoot, expected_dispatch_ids: [],
    sessions: [{
      session_id: `main_${hash(sessionFile).slice(0, 16)}`, kind: 'main',
      role: 'main', session_file: sessionBase, advisor_state: advisorState
    }]
  });
  saveLedger(root, ledger);
  select();
  return { status: 'bound', workflow_id: workflowId, advisor_state: advisorState };
}

/** F2: native task intent is a bounded, non-attested expectation until a matching
 * OMP lifecycle event supplies the actual child identity. Never guess child paths. */
export function nativeDispatchId(workflowId, parentToolCallId, index, agent) {
  if (!safeId(workflowId) || typeof parentToolCallId !== 'string' ||
      !parentToolCallId.trim() || parentToolCallId.length > 256 ||
      !Number.isSafeInteger(index) || index < 0 ||
      !safeId(agent)) throw new Error('native_dispatch_identity_unknown');
  return `native_${hash(JSON.stringify([workflowId, parentToolCallId, index, agent])).slice(0, 32)}`;
}

export function recordNativeDispatches(ledger, parentToolCallId, tasks) {
  if (!Array.isArray(tasks) || tasks.length === 0 || tasks.length > 64)
    throw new Error('native_task_shape_unknown');
  const ids = tasks.map((item, index) =>
    nativeDispatchId(ledger.workflow_id, parentToolCallId, index, item.agent));
  const expected = ledger.inventory.expected_dispatch_ids;
  if (!Array.isArray(expected) || !Array.isArray(ledger.inventory.sessions) ||
      !ledger.inventory.sessions.some(item => item.kind === 'main'))
    throw new Error('native_main_inventory_unavailable');
  let changed = false;
  for (const id of ids) if (!expected.includes(id)) { expected.push(id); changed = true; }
  return { changed, dispatch_ids: ids };
}

function nativeSource(event) {
  if (typeof event.sessionFile !== 'string' || !path.isAbsolute(event.sessionFile) ||
      !event.sessionFile.endsWith('.jsonl') || event.sessionFile.length > 4096)
    throw new Error('native_session_file_unknown');
  const dir = path.dirname(event.sessionFile);
  if (!fs.lstatSync(dir).isDirectory()) throw new Error('native_source_not_directory');
  const root = fs.realpathSync(dir);
  const name = path.basename(event.sessionFile);
  if (!/^[A-Za-z0-9_.-]+\.jsonl$/.test(name) || name === '..jsonl')
    throw new Error('unsafe_native_session_filename');
  if (!fs.existsSync(event.sessionFile) &&
      ['completed', 'failed', 'aborted'].includes(event.status))
    throw new Error('native_session_file_missing');
  if (fs.existsSync(event.sessionFile)) {
    if (!fs.lstatSync(event.sessionFile).isFile() ||
        !within(root, fs.realpathSync(event.sessionFile)))
      throw new Error('unsafe_native_session_file');
  }
  const transcriptDir = path.join(root, name.slice(0, -'.jsonl'.length));
  let advisorState = 'unknown';
  if (fs.existsSync(transcriptDir)) {
    if (!fs.lstatSync(transcriptDir).isDirectory() ||
        !within(root, fs.realpathSync(transcriptDir)))
      throw new Error('unsafe_native_advisor_directory');
    if (fs.readdirSync(transcriptDir).some(adviceName)) advisorState = 'enabled';
  }
  return { source_root: root, session_file: name, advisor_state: advisorState };
}

/** Correlated native lifecycle evidence extends the existing inventory in place.
 * Missing/unsafe session paths remain durable gaps; no false advisor=disabled. */
export function recordNativeChildLifecycle(ledger, event) {
  if (!isObj(event) || !['started', 'completed', 'failed', 'aborted'].includes(event.status) ||
      typeof event.id !== 'string' || !event.id.trim() || event.id.length > 256)
    throw new Error('native_child_identity_unknown');
  const dispatchId = nativeDispatchId(ledger.workflow_id, event.parentToolCallId, event.index, event.agent);
  if (!ledger.inventory.expected_dispatch_ids?.includes(dispatchId))
    throw new Error('native_child_dispatch_not_observed');
  const inv = ledger.inventory;
  inv.native_gaps ||= [];
  const gapPrefix = `native_source_unavailable:${dispatchId}:`;
  let source;
  try { source = nativeSource(event); }
  catch (error) {
    // A started event may precede file materialization. Retain its expected
    // dispatch; terminal failures become durable diagnostics until recovered.
    if (event.status === 'started') return { changed: false, dispatch_id: dispatchId, status: 'awaiting_source' };
    const gap = `${gapPrefix}${error.message}`;
    if (inv.native_gaps.includes(gap)) return { changed: false, dispatch_id: dispatchId, status: 'source_gap' };
    inv.native_gaps = inv.native_gaps.filter(x => !x.startsWith(gapPrefix)).concat(gap);
    return { changed: true, dispatch_id: dispatchId, status: 'source_gap' };
  }
  let changed = false;
  const oldGaps = inv.native_gaps.length;
  inv.native_gaps = inv.native_gaps.filter(x => !x.startsWith(gapPrefix));
  if (inv.native_gaps.length !== oldGaps) changed = true;
  const sameAgent = inv.sessions.find(x => x.kind === 'sub' && x.agent_id === event.id);
  if (sameAgent && (sameAgent.source_root !== source.source_root ||
      sameAgent.session_file !== source.session_file || sameAgent.role !== event.agent)) {
    const gap = `native_agent_session_conflict:${dispatchId}`;
    if (!inv.native_gaps.includes(gap)) { inv.native_gaps.push(gap); changed = true; }
    return { changed, dispatch_id: dispatchId, status: 'conflict' };
  }
  // Warm/revived subagents may emit multiple invocations on the same session
  // file. Represent one physical transcript with multiple dispatch_ids.
  const child = sameAgent || inv.sessions.find(x => x.kind === 'sub' &&
    x.source_root === source.source_root && x.session_file === source.session_file);
  if (child) {
    if (child.agent_id !== event.id || child.role !== event.agent) {
      const gap = `native_session_identity_conflict:${dispatchId}`;
      if (!inv.native_gaps.includes(gap)) { inv.native_gaps.push(gap); changed = true; }
      return { changed, dispatch_id: dispatchId, status: 'conflict' };
    }
    const ids = child.dispatch_ids || [child.dispatch_id];
    if (!ids.includes(dispatchId)) { child.dispatch_ids = [...ids, dispatchId]; changed = true; }
    if (source.advisor_state === 'enabled' && child.advisor_state !== 'enabled') {
      child.advisor_state = 'enabled'; changed = true;
    }
    if (child.lifecycle_status !== event.status &&
        !(child.lifecycle_status !== 'started' && event.status === 'started')) {
      if (child.lifecycle_status && child.lifecycle_status !== 'started' && event.status !== 'started') {
        const gap = `native_terminal_status_conflict:${dispatchId}`;
        if (!inv.native_gaps.includes(gap)) { inv.native_gaps.push(gap); changed = true; }
      } else { child.lifecycle_status = event.status; changed = true; }
    }
  } else {
    inv.sessions.push({
      session_id: `native_${hash(JSON.stringify([ledger.workflow_id, event.id, source.source_root, source.session_file])).slice(0, 24)}`,
      kind: 'sub', role: event.agent, agent_id: event.id,
      dispatch_id: dispatchId, dispatch_ids: [dispatchId],
      session_file: source.session_file, source_root: source.source_root,
      advisor_state: source.advisor_state, settlement: 'unknown',
      lifecycle_status: event.status
    });
    changed = true;
  }
  return { changed, dispatch_id: dispatchId, status: 'registered' };
}

/** A child extension can register nested task calls only when its native id and
 * actual session path match a previously observed, persisted parent child. */
export function findBoundChildLedger(root, childId, childSessionFile) {
  if (!childId || !childSessionFile) return null;
  const { matches } = discoverSessionLedgers(root, childSessionFile, { childId });
  if (matches.length > 1) throw Error('ambiguous_native_child_binding');
  return matches[0] ?? null;
}
