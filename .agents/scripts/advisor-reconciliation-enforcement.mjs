/** Read-only, fail-closed completion preflight. No transitions or approvals. */
import fs from 'node:fs';
import path from 'node:path';
import { createHash } from 'node:crypto';
import { spawnSync } from 'node:child_process';
import {
  assess, reviewCheckpointIssues, unresolvedConcerns, reviewEventId,
  } from './advisor-reconciliation-core.mjs';

const sha = value => createHash('sha256').update(value).digest('hex');
const isObject = v => v !== null && typeof v === 'object' && !Array.isArray(v);
const within = (base, p) => { const r = path.relative(base, p); return r === '' || (r !== '..' && !r.startsWith(`..${path.sep}`) && !path.isAbsolute(r)); };
function regularSafe(base, p) {
  if (!within(base, p) || !fs.lstatSync(p).isFile() || !within(base, fs.realpathSync(p))) throw Error('missing_or_unsafe_source');
}
function pathInSessionRoot(root, relative) {
  if (typeof relative !== 'string' || !relative || path.isAbsolute(relative) || relative.includes('\\') || relative.split('/').some(s => !s || s === '.' || s === '..')) throw Error('unsafe_session_ref');
  const p = path.resolve(root, relative);
  regularSafe(root, p);
  return p;
}
function sessionDir(root, rel) {
  const p = pathInSessionRoot(root, rel);
  if (!p.endsWith('.jsonl')) throw Error('invalid_session_file');
  const dir = p.slice(0, -'.jsonl'.length);
  if (!within(root, dir) || !fs.lstatSync(dir).isDirectory() || !within(root, fs.realpathSync(dir))) throw Error('unsafe_session_dir');
  return dir;
}
const advisorFile = n => n === '__advisor.jsonl' || /^__advisor\.[A-Za-z0-9_-]+\.jsonl$/.test(n);

/** Never mutate the persisted ledger during terminal evaluation. A later note/file is stale, not zero concerns. */
export function transcriptDriftIssues(ledger) {
  const issues = [];
  const inv = ledger.inventory;
  if (!isObject(inv) || typeof inv.sessions_root !== 'string') return ['session_inventory_unavailable'];
  let root;
  try { root = fs.realpathSync(inv.sessions_root); }
  catch { return ['session_root_missing']; }
  const known = new Set();
  const expected = new Set(inv.expected_dispatch_ids || []);
  const seen = new Set();
  for (const item of inv.sessions || []) {
    if (item.kind === 'sub') seen.add(item.dispatch_id);
    if (item.advisor_state === 'disabled') continue;
    if (item.advisor_state !== 'enabled') { issues.push(`advisor_state_unknown:${item.session_id}`); continue; }
    try {
      const dir = sessionDir(root, item.session_file);
      const candidates = fs.readdirSync(dir).filter(advisorFile).sort();
      if (!candidates.length) { issues.push(`advisor_transcript_missing:${item.session_id}`); continue; }
      for (const name of candidates) {
        const key = `${item.session_id}/${name}`;
        known.add(key);
        const watermark = ledger.scan?.watermarks?.[key];
        if (!isObject(watermark) || !Number.isSafeInteger(watermark.offset)) { issues.push(`unscanned_advisor_file:${key}`); continue; }
        const p = path.join(dir, name);
        regularSafe(root, p);
        const bytes = fs.readFileSync(p);
        if (bytes.length !== watermark.offset || sha(bytes) !== watermark.prefix_sha256) issues.push(`advisor_transcript_changed:${key}`);
        else if (bytes.length && bytes.at(-1) !== 10) issues.push(`advisor_transcript_incomplete_tail:${key}`);
      }
    } catch (e) { issues.push(`advisor_source_unavailable:${item.session_id}:${e.message}`); }
  }
  for (const id of expected) if (!seen.has(id)) issues.push(`dispatch_unmapped:${id}`);
  for (const key of Object.keys(ledger.scan?.watermarks || {})) if (!known.has(key)) issues.push(`advisor_source_removed:${key}`);
  return [...new Set(issues)];
}

/** Fingerprint HEAD, index, tracked modifications and untracked bytes, not only git status labels. */
export function workspaceFingerprint(root) {
  const base = fs.realpathSync(root);
  const git = args => {
    const r = spawnSync('git', ['-C', base, ...args], { cwd: base, encoding: 'buffer', shell: false, windowsHide: true, timeout: 15000, maxBuffer: 16 * 1024 * 1024 });
    if (r.error || r.status !== 0) throw Error('git_snapshot_unavailable');
    return r.stdout;
  };
  const top = fs.realpathSync(git(['rev-parse', '--show-toplevel']).toString('utf8').trim());
  if (top !== base) throw Error('git_root_mismatch');
  const h = createHash('sha256');
  for (const args of [['rev-parse','HEAD'], ['diff','--binary','--no-ext-diff','HEAD','--'], ['diff','--binary','--no-ext-diff','--cached','--']]) {
    const bytes = git(args); h.update(String(args.length)); h.update(args.join('\0')); h.update(bytes);
  }
  // Workflow ledger/receipts are generated housekeeping, not a code delta.
  const unknown = git(['ls-files','--others','--exclude-standard','-z']).toString('utf8').split('\0')
    .filter(p => p && !p.replaceAll('\\', '/').startsWith('.agents/orchestration/runtime/')).sort();
  if (unknown.length > 2000) throw Error('too_many_untracked_files');
  let total = 0;
  for (const rel of unknown) {
    const p = path.resolve(base, rel);
    regularSafe(base, p);
    const st = fs.statSync(p);
    total += st.size;
    if (total > 32 * 1024 * 1024) throw Error('untracked_snapshot_budget_exceeded');
    h.update(rel); h.update('\0'); h.update(fs.readFileSync(p));
  }
  return h.digest('hex');
}

/** Structural preflight cannot independently certify OMP advisor settlement or delivery. */
export function completionVerdict(root, ledger, runtime) {
  const problems = [];
  if (!isObject(runtime) || runtime.workflow_id !== ledger.workflow_id) return { status: 'incomplete', problems: ['workflow_identity_mismatch'], outstanding: [] };
  const exec = runtime.execution?.advisor_reconciliation;
  if (exec?.mode !== 'enforce') problems.push('enforce_mode_not_selected');
  if (exec?.ledger_ref !== `.agents/orchestration/runtime/${ledger.workflow_id}-evidence/advisor-concerns.json`) problems.push('canonical_ledger_binding_missing');
  const assessment = assess(ledger);
  problems.push(...assessment.problems.filter(x=>x !== 'batch_a_cannot_certify_pass'));
  if (ledger.inventory?.dispatch_index?.exhaustive !== true) problems.push('dispatch_inventory_not_exhaustive');
  if (ledger.inventory?.dispatch_index?.gaps?.length) problems.push('dispatch_inventory_gaps');
  // The one-shot post-review receipt must match the stored accepted review event.
  // Terminal checking never runs collection or repairs a missing receipt.
  try {
    const expectedEvent = reviewEventId(ledger.workflow_id, ledger.checkpoint || {});
    if (ledger.checkpoint?.reconciliation?.event_id !== expectedEvent ||
        ledger.checkpoint?.reconciliation?.completed !== true ||
        ledger.checkpoint?.reconciliation?.invalidated)
      problems.push('post_review_reconciliation_receipt_missing_or_invalid');
  } catch { problems.push('post_review_reconciliation_receipt_missing_or_invalid'); }
  if (ledger.checkpoint?.source_attestation !== 'verified') problems.push('working_tree_attestation_unverified');
  for (const item of ledger.concerns || []) {
    if (!item.source_refs?.length || item.source_refs.some(s => s.delivery !== 'verified')) problems.push(`advice_delivery_unverified:${item.id}`);
  }
  problems.push(...(ledger.scan?.issues || []), ...transcriptDriftIssues(ledger));
  try { problems.push(...reviewCheckpointIssues(root, ledger, runtime)); }
  catch (e) { problems.push(`review_checkpoint_unavailable:${e.message}`); }
  if (ledger.checkpoint?.workspace_fingerprint) {
    try { if (workspaceFingerprint(root) !== ledger.checkpoint.workspace_fingerprint) problems.push('workspace_changed_since_review'); }
    catch(e) { problems.push(`workspace_snapshot_unavailable:${e.message}`); }
  } else problems.push('workspace_fingerprint_unavailable');
  if (!['CODE_REVIEW','DIFF_REVIEW','RE_REVIEW','COMPLETED'].includes(runtime.current_state)) problems.push('review_stage_not_finalized');
  if (runtime.status === 'cancelled' || runtime.status === 'deferred') problems.push('terminal_state_not_completed');
  const outstanding = unresolvedConcerns(ledger).map(c => c.id);
  // Definitive pass is forbidden until trusted OMP runtime APIs can independently attest all four claims:
  // session ancestry, exhaustive dispatch inventory, accepted advice delivery, drained advisor work.
  // User-edited JSON/CLI decisions are not an attestation; no static field may override this guard.
  problems.push('omp_runtime_certification_not_implemented');
  return { status: problems.length ? 'incomplete' : outstanding.length ? 'needs_resolution' : 'pass', problems: [...new Set(problems)], outstanding };
}
