/** Read-only, fail-closed completion preflight. No transitions or approvals. */
import fs from 'node:fs';
import path from 'node:path';
import { createHash } from 'node:crypto';
import { spawnSync } from 'node:child_process';
import {
  assess, reviewCheckpointIssues, unresolvedConcerns, reviewEventId, loadLedger, loadWorkflowRuntime, ledgerPath, nativeDispatchId
  } from './advisor-reconciliation-core.mjs';

import { canonical, workflowInventory } from './advisor-session.mjs';
const sha = value => createHash('sha256').update(value).digest('hex');
const isObject = v => v !== null && typeof v === 'object' && !Array.isArray(v);
const within = (base, p) => { const r = path.relative(base, p); return r === '' || (r !== '..' && !r.startsWith(`..${path.sep}`) && !path.isAbsolute(r)); };
function regularSafe(base, p) {
  if (!within(base,p)) throw Error('missing_or_unsafe_source');
  let at=base;
  const parts=path.relative(base,p).split(path.sep);
  for(const [index,part] of parts.entries()) {
    at=path.join(at,part);
    const st=fs.lstatSync(at);
    if(st.isSymbolicLink() || (index===parts.length-1?!st.isFile():!st.isDirectory()))
      throw Error('missing_or_unsafe_source');
  }
  if(!within(base,fs.realpathSync(p))) throw Error('missing_or_unsafe_source');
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
export function checkpointVerdict(root, ledger, runtime, {observations = null, retained = null} = {}) {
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
  if (!Array.isArray(inventory.sessions)) problems.push('workflow_inventory_missing');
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
  const drift=retained ? retained.transcript_drift : transcriptDriftIssues(ledger);
  if(observations) observations.transcript_drift=drift;
  problems.push(...(ledger.scan?.issues || []), ...drift);
  try { problems.push(...reviewCheckpointIssues(root, ledger, runtime, retained?.readEvidence)); }
  catch (error) { problems.push(`review_checkpoint_unavailable:${error.message}`); }
  if (!checkpoint.workspace_fingerprint) problems.push('workspace_fingerprint_unavailable');
  else {
    try {
      if(retained?.workspace?.error) throw Error(retained.workspace.error);
      const fingerprint=retained ? retained.workspace.value : workspaceFingerprint(root);
      if(observations) observations.workspace={value:fingerprint};
      if(fingerprint!==checkpoint.workspace_fingerprint) problems.push('workspace_changed_since_review');
    } catch (error) {
      if(observations) observations.workspace={error:error.message};
      problems.push(`workspace_snapshot_unavailable:${error.message}`);
    }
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

export function advisorEnrollmentIssues(root, runtime) {
  const block=runtime.execution?.advisor_reconciliation||{};
  const ref=`.agents/orchestration/runtime/${runtime.workflow_id}-evidence/advisor-completion-policy.json`;
  const exists=fs.existsSync(path.resolve(root,ref));
  if(!block.completion_profile) return exists || block.completion_policy ? ['advisor_profile_removed'] : [];
  try {
    if(block.completion_profile!=='advisor-completion/v1' || runtime.workflow_definition_version!==6 ||
        !['wf_feature_development','wf_bug_resolving','wf_quick_update'].includes(runtime.workflow_name) ||
        !['checkpoint','enforce'].includes(block.mode) || block.completion_policy?.ref!==ref)
      throw Error('profile');
    const file=path.resolve(root,ref); regularSafe(fs.realpathSync(root),file);
    const raw=fs.readFileSync(file), policy=JSON.parse(raw);
    if(sha(raw)!==block.completion_policy.sha256 || policy.contract!=='advisor-completion-policy/v1' ||
        policy.workflow_id!==runtime.workflow_id || policy.workflow_name!==runtime.workflow_name ||
        policy.workflow_definition_version!==6 ||
        ['mode','ledger_ref','completion_profile'].some(k=>policy[k]!==block[k]) ||
        policy.initial_state?.ref!==ref.replace('policy.json','initial-state.json')) throw Error('pin');
    const source=path.resolve(root,policy.initial_state.ref); regularSafe(fs.realpathSync(root),source);
    const bytes=fs.readFileSync(source), initial=JSON.parse(bytes);
    if(sha(bytes)!==policy.initial_state.sha256 || initial.workflow_id!==runtime.workflow_id ||
        initial.history?.length!==0 || initial.previous_state!==null ||
        initial.execution?.project_knowledge?.policy ||
        initial.execution?.advisor_reconciliation?.completion_profile!==block.completion_profile ||
        initial.execution?.advisor_reconciliation?.completion_policy) throw Error('initial');
    return [];
  } catch { return ['advisor_fresh_enrollment_unverified']; }
}

export const COMPLETION_PROFILE = 'advisor-completion/v1';
export const COMPLETION_QUESTION = 'Resolve now, or defer these eligible items individually?';
const obligationTypes = new Set(['unmet_test', 'review_finding', 'documentation', 'comment', 'environment_check']);

/** Eligibility is derived from the accepted original report, not a defer request.
 * Actual test success, accepted review and core settlement remain separate gates. */
function originalObligation(root, ledger, runtime, concern, retained = null, rawVerdict = null, gapReason = null) {
  const cp=ledger.checkpoint||{}, refs=[];
  try {
    if(typeof cp.review_ref!=='string' || !cp.review_ref.startsWith(`.agents/orchestration/runtime/${ledger.workflow_id}-evidence/`) ||
        cp.review_ref.includes('\\') || cp.review_ref.split('/').some(p=>p==='..'||p==='.')) throw Error('report_integrity');
    const reportFile=path.resolve(root,cp.review_ref);
    if(!retained) regularSafe(fs.realpathSync(root),reportFile);
    const raw=retained ? Buffer.from(retained.get(cp.review_ref)??'') : fs.readFileSync(reportFile);
    if(sha(raw)!==cp.review_sha256) throw Error('report_integrity');
    let report;
    try { report=JSON.parse(raw); }
    catch {
      const blocks=[...raw.toString('utf8').matchAll(/```json\s*\n([\s\S]*?)\n```/g)]
        .map(m=>{try{return JSON.parse(m[1]);}catch{return null;}})
        .filter(v=>v && (v.review_findings || v.advisor_obligations || v.result?.review_findings));
      if(blocks.length!==1) throw Error('original_report_projection_unavailable');
      report=blocks[0];
    }
    refs.push({ref:cp.review_ref,sha256:sha(raw)});
    const candidates=[...(report.advisor_obligations||[]),
      ...(report.review_findings||report.findings||report.result?.review_findings||[])];
    const finding=candidates.find(f=>f.concern_id===concern.id ||
      (concern.resolution?.related_finding_id && f.id===concern.resolution.related_finding_id));
    const type=finding?.obligation_type||'review_finding';
    if(!finding || (gapReason && !finding.reconciliation_gap_ids?.includes(gapReason)) || !obligationTypes.has(type) ||
        (type==='review_finding' && !['medium','low'].includes(String(finding.severity).toLowerCase())) ||
        ['blocker','blocking','high','critical'].includes(String(finding.severity).toLowerCase()) ||
        finding.production_failure===true || finding.blocking===true ||
        ['blocker','blocking','high','critical'].includes(String(concern.severity).toLowerCase()))
      throw Error('underlying_obligation_not_eligible');
    const marker=ledger.pending_review;
    const reviewer=(ledger.inventory?.sessions||[]).find(s=>s.kind==='sub' && s.role==='code_reviewer' &&
      s.lifecycle_status==='completed' && s.agent_id===marker?.native_child_id &&
      (s.dispatch_ids||[s.dispatch_id]).includes(marker?.native_dispatch_id) &&
      ledger.inventory.expected_dispatch_ids?.includes(marker?.native_dispatch_id) &&
      sha(path.join(s.source_root||ledger.inventory.sessions_root,s.session_file))===marker?.native_session_sha256);
    if(!reviewer || !marker?.invocation_key || marker.dispatch_cycle+1!==runtime.execution?.review_cycle)
      throw Error('independent_lifecycle_unproven');
    const coreReview=runtime.execution?.project_knowledge?.review;
    if(!coreReview?.boundary || coreReview.report_ref!==cp.review_ref || coreReview.report_sha256!==cp.review_sha256 ||
        coreReview.cycle!==runtime.execution.review_cycle) throw Error('current_review_authority_unproven');
    const readProof=p=>{
      if(!p?.ref?.startsWith(`.agents/orchestration/runtime/${ledger.workflow_id}-evidence/`)) throw Error('unsafe_lifecycle_proof');
      const file=path.resolve(root,p.ref);
      if(!retained) regularSafe(fs.realpathSync(root),file);
      const bytes=retained ? Buffer.from(retained.get(p.ref)??'') : fs.readFileSync(file);
      const pointer={ref:p.ref,sha256:sha(bytes)};
      if(p.sha256 && p.sha256!==pointer.sha256) throw Error('lifecycle_integrity_unproven');
      refs.push(pointer);
      return {value:JSON.parse(bytes),pointer};
    };
    const boundary=readProof(coreReview.boundary);
    const prefix=`.agents/orchestration/runtime/${ledger.workflow_id}-evidence/core-lifecycle-${coreReview.boundary.sha256}`;
    const admitted=readProof({ref:prefix+'-admitted.json'});
    const started=readProof({ref:prefix+'-started.json'});
    const terminal=readProof({ref:prefix+'-terminal.json'});
    if(boundary.value.contract!=='knowledge-core-review-boundary/v1' ||
        admitted.value.contract!=='knowledge-core-native-admission/v1' ||
        !boundary.value.attempt_id || admitted.value.attempt_id!==boundary.value.attempt_id ||
        admitted.value.workflow_id!==ledger.workflow_id || admitted.value.dispatch_id!==boundary.value.dispatch_id ||
        started.value.contract!=='knowledge-core-native-start/v1' ||
        terminal.value.contract!=='knowledge-core-native-terminal/v1' ||
        canonical(admitted.value.boundary)!==canonical(coreReview.boundary) ||
        canonical(started.value.admission)!==canonical(admitted.pointer) ||
        canonical(terminal.value.admission)!==canonical(admitted.pointer) ||
        canonical(terminal.value.started)!==canonical(started.pointer) ||
        terminal.value.status!=='completed' || terminal.value.child_id!==reviewer.agent_id ||
        started.value.child_id!==reviewer.agent_id ||
        started.value.session_sha256!==marker.native_session_sha256 ||
        terminal.value.session_sha256!==marker.native_session_sha256 ||
        sha(admitted.value.tool_call_id)!==marker.native_call_sha256 ||
        nativeDispatchId(ledger.workflow_id,admitted.value.tool_call_id,admitted.value.index,'code_reviewer')!==marker.native_dispatch_id)
      throw Error('independent_lifecycle_binding_unproven');
    const approval=runtime.approval?.knowledge_approval_ref;
    if(typeof approval!=='string' || !approval.startsWith(`.agents/orchestration/runtime/${ledger.workflow_id}-evidence/`) ||
        !['approved','granted'].includes(runtime.approval?.status))
      throw Error('independent_authority_or_approval_unproven');
    const approvalFile=path.resolve(root,approval);
    if(!retained) regularSafe(fs.realpathSync(root),approvalFile);
    const approvalRaw=retained ? Buffer.from(retained.get(approval)??'') : fs.readFileSync(approvalFile);
    if(!approvalRaw.length) throw Error('empty_approval');
    refs.push({ref:approval,sha256:sha(approvalRaw)});
    if(!concern.source_refs?.length || !concern.fingerprint ||
        (ledger.scan?.issues||[]).length ||
        (retained ? (rawVerdict?.problems||[]).some(p=>/transcript|advisor_source|unscanned|dispatch_unmapped/.test(p)) : transcriptDriftIssues(ledger).length))
      throw Error('original_advice_integrity_unproven');
    return {eligible:true,obligation_type:type,independent_evidence_refs:refs,
      original_obligation:finding,lifecycle:{agent_id:reviewer.agent_id,
        dispatch_ids:reviewer.dispatch_ids||[reviewer.dispatch_id],invocation_key:ledger.pending_review.invocation_key}};
  } catch(e) { return {eligible:false,excluded_reason:e.message,independent_evidence_refs:refs}; }
}

/** Query time, prompt text, final-report output and terminal status are not item identity. */
export function completionAssessment(root, workflowId, {decision_pointer=null,requireAnswer=false}={}) {
  let ledger, runtime, raw, mode=null, failure=null;
  const observations={};
  try {
    runtime=loadWorkflowRuntime(root,workflowId);
    mode=runtime.execution?.advisor_reconciliation?.mode;
    ledger=loadLedger(root,workflowId);
    // Only checkpoint/enforce acquire completion obligations. Observe and unenrolled workflows
    // yield an empty frontier so no checkpoint requirement is synthesized; their recorded
    // warnings still surface below.
    raw=mode==='enforce' ? completionVerdict(root,ledger,runtime)
      : mode==='checkpoint' ? checkpointVerdict(root,ledger,runtime,{observations})
      : {status:'not_enrolled',problems:[],outstanding:[],coverage_warnings:[]};
    const enrollmentIssues=advisorEnrollmentIssues(root,runtime);
    if(enrollmentIssues.length) raw={...raw,status:'incomplete',problems:[...raw.problems,...enrollmentIssues]};
  } catch { failure='advisor_evidence_unavailable'; raw={status:'incomplete',problems:[failure],outstanding:[]}; }
  const enrollment=runtime?.execution?.advisor_reconciliation?.completion_policy??null;
  const profile=runtime?.execution?.advisor_reconciliation?.completion_profile??null;
  const boundary={review_cycle:runtime?.execution?.review_cycle??null,
    review_ref:ledger?.checkpoint?.review_ref??null,review_sha256:ledger?.checkpoint?.review_sha256??null,
    invocation_key:ledger?.pending_review?.invocation_key??null};
  const inventory=workflowInventory(root,workflowId);
  const diagnosticsFor=id=>inventory.records.filter(w=>w.contract==='advisor-warning/v1' &&
    w.evidence?.problems?.some(p=>p===id || p.includes(id))).map(w=>({
      category:w.category,reason:w.reason,correlation:w.correlation,evidence:w.evidence}));
  const items=[];
  const add=(id,kind,evidence,eligibility) => {
    const evidence_digest=sha(canonical({workflow_id:workflowId,enrollment,boundary,id,kind,evidence}));
    const key=sha(canonical({namespace:workflowId,enrollment,boundary,id,evidence_digest}));
    items.push({key,id,kind,evidence_digest,evidence,...eligibility,
      actions:kind==='warning'?['resolve','acknowledge','exit']
        :eligibility.eligible && profile===COMPLETION_PROFILE?['resolve','defer','exit']:['resolve','exit']});
  };
  for(const reason of raw.problems||[]) {
    let eligibility={eligible:false,excluded_reason:reason==='omp_runtime_certification_not_implemented'
      ?'certification_cannot_be_deferred':'gap_requires_independently_proven_underlying_obligation'};
    let concern=null;
    // Only a missing receipt/reconciliation may follow an explicitly linked,
    // independently proven eligible obligation. Integrity/unknown-source gaps cannot.
    if(ledger && !ledger.checkpoint?.reconciliation &&
        /^(post_review_reconciliation_receipt_missing_or_invalid|collection_receipt_unverified|reviewer_receipt_binding_mismatch|reviewer_completion_not_acknowledged:pending)$/.test(reason)) {
      const candidates=ledger.concerns.map(c=>({concern:c,
        eligibility:originalObligation(root,ledger,runtime,c,null,null,reason)})).filter(c=>c.eligibility.eligible);
      if(candidates.length===1) ({concern,eligibility}=candidates[0]);
    }
    add(reason,'gap',{reason,boundary,concern,diagnostics:diagnosticsFor(reason),
      receipt:ledger?.checkpoint?.reconciliation??null,collection:ledger?.checkpoint?.collection??null},eligibility);
  }
  for(const id of raw.outstanding||[]) {
    const concern=ledger.concerns.find(c=>c.id===id);
    const eligibility=originalObligation(root,ledger,runtime,concern);
    const sources=Object.fromEntries(Object.entries(ledger.scan?.watermarks||{}).filter(([k])=>
      concern.source_refs.some(s=>s.record_key?.startsWith(k+':'))));
    add(id,'concern',{concern,sources,boundary,diagnostics:diagnosticsFor(id)},eligibility);
  }
  // Workflow correlation is mandatory; unassigned diagnostics are a separate view.
  // A warning stays open until settled: derived from repaired ledger/verdict state, or by an
  // explicit user acknowledgement recorded through workflow-answer (applied after the recorded
  // answers are read below). Agent-authored repair notes never settle. Observe/unenrolled
  // workflows keep every actual warning visible; the absence of checkpoint obligations never
  // settles one. Originals are retained and settled ones are listed in settled_warnings.
  const settled=[];
  const enrolled=mode==='checkpoint' || mode==='enforce';
  const verdictClean=enrolled && !failure && !(raw.problems||[]).length;
  const settlement=w=>derivedSettlement(ledger,workflowId,w) ??
    (verdictClean && ['D2','D3','D5'].includes(w.category) ? {basis:'verdict_clean'} : null);
  const warningOpen=w=>{
    if(enrolled && w.category==='D2' && w.evidence?.problems?.some(p=>(raw.problems||[]).includes(p))) return false;
    const done=settlement(w);
    if(done) { settled.push({occurrence_id:w.occurrence_id,category:w.category,reason:w.reason,...done}); return false; }
    return true;
  };
  for(const w of inventory.records.filter(v=>v.contract==='advisor-warning/v1' && warningOpen(v)))
    add(w.occurrence_id,'warning',{occurrence_id:w.occurrence_id,record_sha256:w.record_sha256,
      category:w.category,reason:w.reason,correlation:w.correlation,evidence:w.evidence},
      {eligible:false,excluded_reason:'diagnostic_requires_resolution'});
  for(const reason of inventory.diagnostics) add(reason,'gap',{reason},{eligible:false,excluded_reason:'workflow_inventory_unverified'});
  const accepted=new Map();
  if(requireAnswer && !decision_pointer) throw Error('verified_individual_answers_required');
  const pointers=[runtime?.execution?.advisor_reconciliation?.completion_decision,
    ...inventory.records.filter(v=>v.contract==='advisor-workflow-answer/v1').map(v=>v.decision),decision_pointer].filter(Boolean);
  for(const p of pointers) {
    try {
      const verified=approvedCompletionItems(root,runtime,items,p);
      if(requireAnswer && p===decision_pointer && !verified.length) throw Error('verified_individual_answers_required');
      for(const item of verified) {
        const prior=accepted.get(item.key);
        if(prior && canonical(prior)!==canonical(item)) throw Error('conflicting_recorded_answers');
        accepted.set(item.key,item);
      }
    } catch(error) {
      if(requireAnswer && p===decision_pointer) throw error;
      add('recorded_decision_unverified:'+p.sha256,'gap',{pointer:p},
        {eligible:false,excluded_reason:'recorded_answer_requires_reconciliation'});
    }
  }
  // An acknowledged warning is bound to its exact occurrence/record digest through the item
  // evidence digest; any change yields a new key and the warning reopens.
  for(let i=items.length-1;i>=0;i--) {
    const item=items[i],answer=accepted.get(item.key);
    if(item.kind!=='warning' || answer?.action!=='acknowledge' || answer.evidence_digest!==item.evidence_digest) continue;
    settled.push({occurrence_id:item.evidence.occurrence_id,category:item.evidence.category,
      reason:item.evidence.reason,basis:'user_acknowledgement',approval_ref:answer.approval_ref});
    items.splice(i,1);
  }
  const unanswered=items.filter(item=>accepted.get(item.key)?.evidence_digest!==item.evidence_digest);
  return {contract:'advisor-completion-assessment/v1',workflow_id:workflowId,completion_profile:profile,
    profile_pin:enrollment,boundary,raw_verdict:raw,observations,coverage_certified:false,items,
    decision_required:unanswered.length>0,unanswered_keys:unanswered.map(i=>i.key),
    question:unanswered.length?COMPLETION_QUESTION:null,
    available_actions:['resolve_now','settled_cancel','isolated_successor'],
    unassigned:workflowInventory(root,null),
    answered_keys:[...accepted.keys()],settled_warnings:settled,
    ledger_sha256:(()=>{try{return ledger?sha(fs.readFileSync(ledgerPath(root,workflowId))):null;}catch{return null;}})()};
}

function pinnedBytes(root,workflow,p) {
  const prefix=`.agents/orchestration/runtime/${workflow}-evidence/`;
  if(!p || Object.keys(p).sort().join(',')!=='ref,sha256' || typeof p.ref!=='string' ||
      !p.ref.startsWith(prefix) || p.ref.includes('\\') || p.ref.split('/').some(s=>s==='.'||s==='..'))
    throw Error('unsafe_completion_pointer');
  const file=path.resolve(root,p.ref); regularSafe(fs.realpathSync(root),file);
  const bytes=fs.readFileSync(file);
  if(sha(bytes)!==p.sha256) throw Error('completion_evidence_changed');
  return bytes;
}
const pinnedCompletionValue=(root,workflow,p)=>JSON.parse(pinnedBytes(root,workflow,p));

/** D4 lifecycle/inventory warnings settle once the ledger records the exact native dispatch as
 * terminal (a repaired late callback or re-synced inventory). Other categories have no derivation. */
function derivedSettlement(ledger,workflow,w) {
  if(!ledger || w.category!=='D4' || typeof w.correlation?.call_id!=='string') return null;
  const terminal=s=>s.kind==='sub' && ['completed','failed','aborted'].includes(s.lifecycle_status);
  const has=(s,id)=>(s.dispatch_ids||[s.dispatch_id]).includes(id);
  try {
    if(w.evidence?.tasks)
      return w.evidence.tasks.every((task,index)=>{
        const id=nativeDispatchId(workflow,w.correlation.call_id,index,task.agent);
        return ledger.inventory.sessions.some(s=>terminal(s) && has(s,id));
      }) ? {basis:'ledger_dispatch_recorded'} : null;
    // Lifecycle-only warning: the child must be terminal under the exact expected dispatch,
    // with no remaining native gap for it.
    const {child_id,index}=w.correlation;
    const child=ledger.inventory.sessions.find(s=>terminal(s) && s.agent_id===child_id);
    if(typeof child_id!=='string' || !Number.isSafeInteger(index) || !child) return null;
    const id=nativeDispatchId(workflow,w.correlation.call_id,index,child.role);
    return has(child,id) && ledger.inventory.expected_dispatch_ids?.includes(id) &&
      !(ledger.inventory.native_gaps||[]).some(g=>g.includes(id))
      ? {basis:'ledger_lifecycle_recorded'} : null;
  } catch { return null; }
}

/** An explicit user answer is the only way to settle a warning that is not derivably settled.
 * Such a decision is separate from the completion (defer) decision: every entry is an
 * `acknowledge` of one warning item, backed by an individual user approval record. */
export function approvedCompletionItems(root,runtime,items,pointer) {
  const workflow=runtime.workflow_id,block=runtime.execution?.advisor_reconciliation;
  const decision=pinnedCompletionValue(root,workflow,pointer);
  const entries=Array.isArray(decision.items) ? decision.items : null;
  const acknowledgements=entries?.filter(e=>e?.action==='acknowledge').length??0;
  if(acknowledgements && acknowledgements!==entries.length) throw Error('acknowledgement_decision_must_be_separate');
  const acknowledging=acknowledgements>0;
  if(!acknowledging && block?.completion_profile!==COMPLETION_PROFILE) throw Error('fresh_completion_profile_required');
  const pin=block?.completion_policy??null;
  const snapshot=pinnedCompletionValue(root,workflow,decision.assessment);
  if(decision.contract!=='advisor-completion-decision/v1' || decision.workflow_id!==workflow ||
      canonical(decision.profile_pin??null)!==canonical(pin) ||
      snapshot.contract!=='advisor-completion-assessment/v1' || snapshot.workflow_id!==workflow ||
      canonical(snapshot.profile_pin??null)!==canonical(pin) || !entries ||
      // Acknowledgements bind to the exact warning digest, not the transition history.
      (!acknowledging && decision.source_history_digest!==sha(canonical(runtime.current_state==='COMPLETED'
        ? (runtime.history||[]).slice(0,-1) : runtime.history||[]))))
    throw Error('recorded_decision_identity_mismatch');
  const seen=new Set(),accepted=[];
  for(const entry of entries) {
    if(seen.has(entry.key)) throw Error('duplicate_recorded_answer');
    seen.add(entry.key);
    const current=items.find(i=>i.key===entry.key),prior=snapshot.items.find(i=>i.key===entry.key);
    if(!current || current.evidence_digest!==entry.evidence_digest) continue; // Changed keys ask again.
    if(entry.action==='acknowledge') {
      if(current.kind!=='warning' || prior?.evidence_digest!==current.evidence_digest ||
          typeof entry.approval_verbatim!=='string' || !entry.approval_verbatim.trim() ||
          [pointer.ref,decision.assessment?.ref].includes(entry.approval_ref?.ref))
        throw Error('recorded_acknowledgement_not_eligible');
      const approval=pinnedCompletionValue(root,workflow,entry.approval_ref);
      const expected={contract:'advisor-item-approval/v1',workflow_id:workflow,profile_pin:pin,
        key:entry.key,evidence_digest:entry.evidence_digest,action:'acknowledge',source:'user',
        user_message:entry.approval_verbatim};
      if(canonical({...approval,profile_pin:approval.profile_pin??null})!==canonical(expected))
        throw Error('individual_user_approval_mismatch');
      accepted.push(entry);
      continue;
    }
    if(!current.eligible || !prior?.eligible || prior.evidence_digest!==current.evidence_digest ||
        entry.action!=='defer' || entry.obligation_type!==current.obligation_type ||
        canonical(entry.independent_evidence_refs)!==canonical(current.independent_evidence_refs))
      throw Error('recorded_defer_not_eligible');
    const fields=['obligation','impact','owner','revisit_condition','approval_verbatim'];
    if(fields.some(k=>typeof entry[k]!=='string'||!entry[k].trim())) throw Error('incomplete_recorded_terms');
    const approval=pinnedCompletionValue(root,workflow,entry.approval_ref);
    const expected={contract:'advisor-item-approval/v1',workflow_id:workflow,profile_pin:block.completion_policy,
      key:entry.key,evidence_digest:entry.evidence_digest,action:'defer',source:'user',
      user_message:entry.approval_verbatim,
      ...Object.fromEntries(fields.filter(k=>k!=='approval_verbatim').map(k=>[k,entry[k]]))};
    if(canonical(approval)!==canonical(expected)) throw Error('individual_user_approval_mismatch');
    for(const p of entry.independent_evidence_refs) {
      const file=path.resolve(root,p.ref);regularSafe(fs.realpathSync(root),file);
      if(sha(fs.readFileSync(file))!==p.sha256) throw Error('original_evidence_changed');
    }
    accepted.push(entry);
  }
  return accepted;
}

/** Replay original values, never today's Git or mutable canonical ledger.
 * Eligibility is rederived from the retained accepted report and approval bytes. */
export function validateRetainedAssessment(root, value) {
  const {assessment:a,source,ledger,evidence_closure:closure}=value;
  if(a?.contract!=='advisor-completion-assessment/v1' || source?.workflow_id!==a.workflow_id ||
      ledger?.workflow_id!==a.workflow_id || !Array.isArray(a.items)) throw Error('invalid_retained_assessment');
  const enrollment=source.execution?.advisor_reconciliation?.completion_policy??null;
  const boundary={review_cycle:source.execution?.review_cycle??null,
    review_ref:ledger.checkpoint?.review_ref??null,review_sha256:ledger.checkpoint?.review_sha256??null,
    invocation_key:ledger.pending_review?.invocation_key??null};
  if(canonical(a.boundary)!==canonical(boundary) || canonical(a.profile_pin)!==canonical(enrollment))
    throw Error('retained_boundary_mismatch');
  const retained=new Map();
  for(const item of closure) {
    if(sha(item.text)!==item.original.sha256 || retained.has(item.original.ref)) throw Error('retained_original_mismatch');
    retained.set(item.original.ref,item.text);
  }
  if(source.execution?.advisor_reconciliation?.mode==='checkpoint') {
    if(!Array.isArray(a.observations?.transcript_drift)) throw Error('retained_observations_missing');
    const replay=checkpointVerdict(root,ledger,source,{retained:{
      transcript_drift:a.observations.transcript_drift,workspace:a.observations.workspace,
      readEvidence:ref=>{if(!retained.has(ref)) throw Error('retained_source_unavailable');return Buffer.from(retained.get(ref));}
    }});
    if(canonical(replay)!==canonical(a.raw_verdict)) throw Error('retained_raw_verdict_mismatch');
  }
  const expectedIds=new Set([...(a.raw_verdict.problems||[]),...(a.raw_verdict.outstanding||[])]);
  const seen=new Set();
  for(const item of a.items) {
    if(seen.has(item.key)) throw Error('duplicate_retained_item');
    seen.add(item.key);
    const evidence_digest=sha(canonical({workflow_id:a.workflow_id,enrollment,boundary,id:item.id,kind:item.kind,evidence:item.evidence}));
    const key=sha(canonical({namespace:a.workflow_id,enrollment,boundary,id:item.id,evidence_digest}));
    if(key!==item.key || evidence_digest!==item.evidence_digest) throw Error('retained_item_digest_mismatch');
    if(item.kind==='concern' || item.eligible) {
      if(item.kind==='gap' && (ledger.checkpoint?.reconciliation ||
          !/^(post_review_reconciliation_receipt_missing_or_invalid|collection_receipt_unverified|reviewer_receipt_binding_mismatch|reviewer_completion_not_acknowledged:pending)$/.test(item.id)))
        throw Error('retained_gap_not_deferrable');
      const concern=ledger.concerns.find(c=>c.id===(item.evidence.concern?.id??item.id));
      if(!concern || canonical(item.evidence.concern)!==canonical(concern)) throw Error('retained_concern_mismatch');
      const eligible=originalObligation(root,ledger,source,concern,retained,a.raw_verdict,item.kind==='gap'?item.id:null);
      for(const field of Object.keys(eligible)) if(canonical(item[field])!==canonical(eligible[field])) throw Error('retained_eligibility_mismatch');
    } else if(item.eligible) throw Error('unproven_gap_eligibility');
    expectedIds.delete(item.id);
  }
  if(expectedIds.size) throw Error('retained_items_incomplete');
  if(a.raw_verdict.status==='pass' && ((a.raw_verdict.problems||[]).length || (a.raw_verdict.outstanding||[]).length))
    throw Error('synthetic_raw_pass');
  if(source.execution?.advisor_reconciliation?.mode==='enforce' &&
      !a.raw_verdict.problems?.includes('omp_runtime_certification_not_implemented')) throw Error('certification_gap_removed');
  return {status:'verified'};
}
