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
    if (item.kind === 'sub') for (const id of (item.dispatch_ids || [item.dispatch_id])) seen.add(id);
    if (item.advisor_state === 'disabled') continue;
    if (item.advisor_state !== 'enabled') { issues.push(`advisor_state_unknown:${item.session_id}`); continue; }
    try {
      // Native child session artifacts may live outside the main sessions_root.
      const sourceRoot = item.source_root ? fs.realpathSync(item.source_root) : root;
      if (item.source_root && (!path.isAbsolute(item.source_root) ||
          !fs.lstatSync(item.source_root).isDirectory()))
        throw Error('unsafe_native_session_root');
      const dir = sessionDir(sourceRoot, item.session_file);
      const candidates = fs.readdirSync(dir).filter(advisorFile).sort();
      if (!candidates.length) { issues.push(`advisor_transcript_missing:${item.session_id}`); continue; }
      for (const name of candidates) {
        const key = `${item.session_id}/${name}`;
        known.add(key);
        const watermark = ledger.scan?.watermarks?.[key];
        if (!isObject(watermark) || !Number.isSafeInteger(watermark.offset)) { issues.push(`unscanned_advisor_file:${key}`); continue; }
        const p = path.join(dir, name);
        regularSafe(sourceRoot, p);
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

/** Lean V3.1: validate the native review obligation without claiming full OMP delivery/settlement. */
export function checkpointVerdict(root, ledger, runtime) {
  const problems = [];
  const coverage_warnings = ['native_advisor_delivery_and_settlement_not_certified'];
  if (!isObject(runtime) || runtime.workflow_id !== ledger.workflow_id)
    return { status: 'incomplete', problems: ['workflow_identity_mismatch'], outstanding: [], coverage_warnings };
  if (runtime.execution?.advisor_reconciliation?.mode !== 'checkpoint') problems.push('checkpoint_mode_not_selected');
  if (runtime.execution?.advisor_reconciliation?.ledger_ref !==
      `.agents/orchestration/runtime/${ledger.workflow_id}-evidence/advisor-concerns.json`)
    problems.push('canonical_ledger_binding_missing');
  const marker = ledger.pending_review;
  const checkpoint = ledger.checkpoint || {};
  const receipt = checkpoint.reconciliation;
  if (!marker) problems.push('reviewer_completion_marker_missing');
  else if (marker.state !== 'acknowledged') problems.push(`reviewer_completion_not_acknowledged:${marker.state}`);
  if (!receipt?.completed || receipt?.invalidated) problems.push('post_review_reconciliation_receipt_missing_or_invalid');
  // F3: a completed attempt from pre-F3 never proves successful collection.
  // Only an explicit complete-known-sources receipt can authorize checkpoint.
  if (receipt?.collection_status !== 'complete' ||
      receipt?.scan_issue_count !== 0 || receipt?.dispatch_gap_count !== 0)
    problems.push('collection_receipt_unverified');
  if (checkpoint.collection?.status !== 'complete')
    problems.push('collection_incomplete_or_unverified');
  try {
    const eventId = reviewEventId(ledger.workflow_id, checkpoint);
    if (receipt?.event_id !== eventId || marker?.event_id !== eventId ||
        receipt?.invocation_key !== marker?.invocation_key ||
        marker?.review_state !== checkpoint.review_state ||
        marker?.review_cycle !== checkpoint.review_cycle ||
        marker?.review_ref !== checkpoint.review_ref ||
        marker?.review_sha256 !== checkpoint.review_sha256 ||
        !Number.isSafeInteger(marker?.dispatch_cycle) ||
        marker?.review_cycle !== marker.dispatch_cycle + 1)
      problems.push('reviewer_receipt_binding_mismatch');
  } catch { problems.push('reviewer_receipt_binding_mismatch'); }
  const inventory = ledger.inventory || {};
  if (!Array.isArray(inventory.sessions) || !inventory.sessions.some(s => s.kind === 'main'))
    problems.push('main_session_inventory_missing');
  if (inventory.attestation !== 'verified') coverage_warnings.push('session_lineage_unverified');
  if (inventory.dispatch_index?.exhaustive !== true) coverage_warnings.push('dispatch_inventory_not_exhaustive');
  if (inventory.dispatch_index?.gaps?.length) problems.push('known_dispatch_inventory_gaps');
  problems.push(...(inventory.native_gaps || []));
  for (const session of inventory.sessions || []) {
    if (session.advisor_state === 'enabled' && session.settlement !== 'verified')
      coverage_warnings.push(`advisor_settlement_unverified:${session.session_id}`);
  }
  for (const concern of ledger.concerns || []) {
    if ((concern.source_refs || []).some(s => s.delivery !== 'verified'))
      coverage_warnings.push(`advice_delivery_unverified:${concern.id}`);
  }
  problems.push(...(ledger.scan?.issues || []), ...transcriptDriftIssues(ledger));
  try { problems.push(...reviewCheckpointIssues(root, ledger, runtime)); }
  catch (error) { problems.push(`review_checkpoint_unavailable:${error.message}`); }
  if (!checkpoint.workspace_fingerprint) problems.push('workspace_fingerprint_unavailable');
  else {
    try { if (workspaceFingerprint(root) !== checkpoint.workspace_fingerprint) problems.push('workspace_changed_since_review'); }
    catch (error) { problems.push(`workspace_snapshot_unavailable:${error.message}`); }
  }
  const outstanding = unresolvedConcerns(ledger).map(c => c.id);
  return { status: problems.length ? 'incomplete' : outstanding.length ? 'needs_resolution' : 'pass',
    problems: [...new Set(problems)], outstanding, coverage_warnings: [...new Set(coverage_warnings)] };
}

/** Bounded, read-only task-dispatch preflight; never scans transcripts or Git.
 * A remediating workflow may proceed with routed material concerns; only
 * the terminal checkpoint check can authorize completion. */
export function dispatchCheckpointVerdict(root, ledger, runtime) {
  const problems = [];
  if (!isObject(runtime) || runtime.workflow_id !== ledger.workflow_id)
    return { status: 'blocked', problems: ['workflow_identity_mismatch'] };
  if (runtime.execution?.advisor_reconciliation?.mode !== 'checkpoint') return { status: 'allow', problems: [] };
  const marker = ledger.pending_review;
  // Prior to the first reviewer completion ordinary implementation/testing is unaffected.
  if (!marker && runtime.execution?.review_cycle === 0) return { status: 'allow', problems: [] };
  if (!marker) return { status: 'blocked', problems: ['reviewer_completion_marker_missing'] };
  if (marker.state !== 'acknowledged') return {
    status: 'blocked', problems: [`reviewer_completion_not_acknowledged:${marker.state}`]
  };
  const cp = ledger.checkpoint || {};
  const receipt = cp.reconciliation;
  try {
    const expected = reviewEventId(ledger.workflow_id, cp);
    if (receipt?.event_id !== expected || receipt?.invocation_key !== marker.invocation_key ||
        receipt.completed !== true || receipt.invalidated ||
        receipt.collection_status !== 'complete' || receipt.scan_issue_count !== 0 ||
        receipt.dispatch_gap_count !== 0 || cp.collection?.status !== 'complete' ||
        marker.event_id !== expected ||
        marker.review_state !== cp.review_state || marker.review_cycle !== cp.review_cycle ||
        marker.review_ref !== cp.review_ref || marker.review_sha256 !== cp.review_sha256 ||
        !Number.isSafeInteger(marker.dispatch_cycle) ||
        marker.review_cycle !== marker.dispatch_cycle + 1 ||
        runtime.execution?.review_cycle !== marker.review_cycle)
      problems.push('reviewer_receipt_binding_mismatch');
  } catch { problems.push('reviewer_receipt_binding_mismatch'); }

  // A cheap report-digest check detects source replacement without Git subprocesses.
  const ref = cp.review_ref;
  const base = fs.realpathSync(root);
  const prefix = `.agents/orchestration/runtime/${ledger.workflow_id}-evidence/`;
  try {
    if (typeof ref !== 'string' || !ref.startsWith(prefix) || ref.includes('\\') ||
        ref.split('/').some(x => x === '.' || x === '..')) throw Error('unsafe_review_ref');
    const abs = path.resolve(base, ref);
    regularSafe(base, abs);
    const data = fs.readFileSync(abs);
    if (data.length > 8 * 1024 * 1024 || sha(data) !== cp.review_sha256 ||
        runtime.artifacts?.[cp.review_state === 'RE_REVIEW' ? 're_review_report' : 'review_report'] !== ref)
      problems.push('review_report_stale');
  } catch { problems.push('review_report_missing_or_unsafe'); }

  const material = unresolvedConcerns(ledger);
  // The existing workflow transition contract owns remediation/approval checks.
  // Allow work in an established remediation/verification state, not completion.
  const remediationStates = new Set([
    'REMEDIATION', 'REMEDIATION_PLANNING', 'REMEDIATION_APPROVAL',
    'TESTING', 'TEST_REMEDIATION', 'REVIEW_TRIAGE', 'EVIDENCE_VERIFICATION'
  ]);
  if (material.length && !remediationStates.has(runtime.current_state))
    problems.push(`untriaged_material_concerns:${material.map(c => c.id).slice(0, 4).join(',')}`);
  return { status: problems.length ? 'blocked' : 'allow', problems, outstanding: material.map(c => c.id) };
}
