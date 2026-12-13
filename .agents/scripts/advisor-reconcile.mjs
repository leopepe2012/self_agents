#!/usr/bin/env node
/** One-shot, review-event-bound CLI. No background/session-stop collection. */
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { completionVerdict, checkpointVerdict, completionAssessment, validateRetainedAssessment, transcriptDriftIssues, workspaceFingerprint } from './advisor-reconciliation-enforcement.mjs';
import { sessionInventory, recordAnswer, digest } from './advisor-session.mjs';
import { advisorReportRef, writeAdvisorReconciliationHtmlReport, writeAdvisorReconciliationMarkdownReport } from './advisor-reconciliation-report.mjs';
import {
  assess, collect, loadLedger, registerInventory, saveLedger,
  loadWorkflowRuntime, currentReviewEvent, markAcceptedReview, reviewCheckpointIssues,
  syncAcceptedDispatchHints, applyConcernDisposition, unresolvedConcerns
} from './advisor-reconciliation-core.mjs';

const commands = ['register', 'sync-dispatches', 'reconcile', 'review', 'decide', 'collect', 'check', 'summary', 'report', 'session-inventory', 'session-answer', 'completion-assessment', 'validate-completion-assessment'];
export function run(argv) {
  const [command, ...args] = argv;
  const flags = {};
  for (let i = 0; i < args.length; i += 2) {
    if (!args[i]?.startsWith('--') || !args[i + 1]) throw new Error('expected --key value pairs');
    const key = args[i].slice(2);
    if (Object.hasOwn(flags, key)) throw new Error(`duplicate --${key}`);
    flags[key] = args[i + 1];
  }
  if (!commands.includes(command)) throw new Error(`usage: advisor-reconcile.mjs ${commands.join('|')} --root PATH --workflow-id ID`);
  if (!flags.root) throw new Error('--root required');
  const root = path.resolve(flags.root);
  if(command==='session-inventory') {
    if(!flags['session-sha256'] && flags.unassigned!=='true') throw Error('--session-sha256 or --unassigned true required');
    return sessionInventory(root,{session_sha256:flags['session-sha256']??null,unassigned:flags.unassigned==='true'});
  }
  if(!flags['workflow-id']) throw Error('--workflow-id required');
  if(command==='validate-completion-assessment') {
    const value=JSON.parse(fs.readFileSync(0,'utf8'));
    if(value.assessment?.workflow_id!==flags['workflow-id']) throw Error('retained_workflow_mismatch');
    return validateRetainedAssessment(root,value);
  }
  if(command==='completion-assessment' || command==='session-answer') {
    let decision_pointer=null;
    if(flags.decision) {
      const ref=flags.decision, prefix=`.agents/orchestration/runtime/${flags['workflow-id']}-evidence/`;
      if(!ref.startsWith(prefix) || ref.includes('\\') || ref.split('/').some(p=>p==='.'||p==='..'))
        throw Error('workflow_local_decision_required');
      decision_pointer={ref,sha256:digest(fs.readFileSync(path.resolve(root,ref)))};
    }
    const value=completionAssessment(root,flags['workflow-id'],
      {session_sha256:flags['session-sha256']??null,decision_pointer});
    if(command==='completion-assessment') return value;
    if(!decision_pointer || !value.answered_keys.length) throw Error('verified_individual_answers_required');
    return recordAnswer(root,flags['session-sha256'],flags['workflow-id'],decision_pointer);
  }
  if (command !== 'report' && flags.format !== undefined)
    throw new Error('--format is supported only for report');
  if (command === 'report' && flags.format && !['html', 'md'].includes(flags.format))
    throw new Error('--format must be html or md');
  const ledger = loadLedger(root, flags['workflow-id']);
  if (command === 'report') {
    // Export only. No collection, ledger mutation or checkpoint evaluation.
    const report = flags.format === 'md'
      ? writeAdvisorReconciliationMarkdownReport(root, ledger,
          loadWorkflowRuntime(root, ledger.workflow_id))
      : writeAdvisorReconciliationHtmlReport(root, ledger.workflow_id);
    return { workflow_id: ledger.workflow_id, status: 'report_written', ...report };
  }
  if (command === 'register') {
    if (!flags.inventory) throw new Error('--inventory required for register');
    registerInventory(ledger, JSON.parse(fs.readFileSync(path.resolve(flags.inventory), 'utf8')));
    saveLedger(root, ledger);
    return { status: 'registered_unverified', workflow_id: ledger.workflow_id };
  }
  let changed = false;
  let result = null;
  if (command === 'sync-dispatches') {
    result = syncAcceptedDispatchHints(root, ledger, loadWorkflowRuntime(root, ledger.workflow_id));
    changed = true;
  } else if (command === 'reconcile' || command === 'review') {
    // Only the accepted/persisted code_reviewer result triggers this command.
    // No task/session lifecycle callback is allowed to scan advisor transcripts.
    const runtime = loadWorkflowRuntime(root, ledger.workflow_id);
    const event = currentReviewEvent(root, runtime);
    const checkpointMode = runtime.execution?.advisor_reconciliation?.mode === 'checkpoint';
    const pending = ledger.pending_review;
    if (checkpointMode) {
      if (!pending) throw new Error('pending_review_missing: reviewer completion must be observed first');
      if (!['pending', 'acknowledged'].includes(pending.state))
        throw new Error('reviewer_completion_not_pending: ' + pending.state);
      if (!/^[a-f0-9]{64}$/.test(pending.invocation_key || '') ||
          pending.review_state !== runtime.current_state) throw new Error('reviewer_invocation_or_state_mismatch');
      if (!Number.isSafeInteger(pending.dispatch_cycle) || pending.dispatch_cycle < 0)
        throw new Error('reviewer_dispatch_cycle_unknown: trusted native dispatch snapshot required');
      if (event.review_cycle !== pending.dispatch_cycle + 1)
        throw new Error('review_cycle_not_advanced_or_skipped: expected exactly one cycle increment');
      if (pending.state === 'acknowledged' &&
          (pending.review_cycle !== event.review_cycle || pending.review_ref !== event.review_ref ||
           pending.review_sha256 !== event.review_sha256 || pending.event_id !== event.event_id))
        throw new Error('acknowledged_review_artifact_mismatch');
    }
    const previous = ledger.checkpoint?.reconciliation;
    if (previous?.event_id === event.event_id && previous.completed && !previous.invalidated &&
        (!checkpointMode || (pending?.state === 'acknowledged' &&
          previous.invocation_key === pending.invocation_key &&
          previous.collection_status === 'complete' &&
          previous.scan_issue_count === 0 && previous.dispatch_gap_count === 0))) {
      return { workflow_id: ledger.workflow_id, status: 'already_reconciled',
        report_ref: fs.existsSync(path.resolve(root, advisorReportRef(ledger.workflow_id)))
          ? advisorReportRef(ledger.workflow_id) : null,
        event_id: event.event_id,
        mode: runtime.execution?.advisor_reconciliation?.mode || 'observe',
        collection: { status: previous.collection_status || 'unverified',
          sessions_scanned: previous.sessions_scanned ?? 0, known_gaps: [] },
        coverage_certified: false,
        outstanding: unresolvedConcerns(ledger).map(c => c.id), scan_issues: [...(ledger.scan?.issues || [])] };
    }
    if (checkpointMode && pending.state !== 'pending')
      throw new Error('acknowledged_review_receipt_missing_or_invalid');
    let dispatchSync;
    try { dispatchSync = syncAcceptedDispatchHints(root, ledger, runtime); }
    catch (error) {
      // Legacy/partial dispatch evidence must not prevent one-shot note collection.
      dispatchSync = { exhaustive: false, gaps: [`dispatch_inventory_unavailable:${error.message}`] };
      ledger.inventory.dispatch_index = { origin: 'unavailable', exhaustive: false, gaps: dispatchSync.gaps };
    }
    const captured = markAcceptedReview(root, ledger, runtime);
    // Refresh unknown advisor state only once at the accepted review boundary.
    collect(ledger, { refreshAdvisorState: true });
    try { ledger.checkpoint.workspace_fingerprint = workspaceFingerprint(root); delete ledger.checkpoint.workspace_fingerprint_error; }
    catch (error) { ledger.checkpoint.workspace_fingerprint = null; ledger.checkpoint.workspace_fingerprint_error = error.message; }

    // A missing optional result-contract index is not a gap. A malformed
    // submitted index, known native gap, drift or failed snapshot is.
    const scanIssues = [...(ledger.scan?.issues || [])];
    const hintIssues = dispatchSync.gaps || [];
    const driftIssues = checkpointMode ? transcriptDriftIssues(ledger) : [];
    const fingerprintIssues = checkpointMode && !ledger.checkpoint.workspace_fingerprint
      ? ['workspace_fingerprint_unavailable'] : [];
    const knownGaps = [...new Set([...scanIssues, ...hintIssues, ...driftIssues, ...fingerprintIssues])];
    const sessionsScanned = (ledger.inventory.sessions || []).filter(item =>
      item.advisor_state === 'enabled' && !scanIssues.some(problem =>
        problem === `missing_advisor_transcript:${item.session_id}` ||
        problem.startsWith(`${item.session_id}:`) ||
        problem.includes(`${item.session_id}/`))).length;
    ledger.checkpoint.collection = {
      status: knownGaps.length ? 'incomplete' : 'complete',
      sessions_scanned: sessionsScanned, known_gaps: knownGaps,
      attempted_at: new Date().toISOString()
    };
    if (knownGaps.length) {
      // This is a recorded diagnostic *attempt*, not a review receipt.
      // Keep the same native reviewer obligation pending so explicit retry
      // after fixing the known gaps can collect and acknowledge exactly once.
      delete ledger.checkpoint.reconciliation;
      result = { status: 'collection_incomplete', mode: runtime.execution?.advisor_reconciliation?.mode || 'observe',
        event_id: event.event_id, collection: ledger.checkpoint.collection,
        scan_issues: scanIssues, dispatch_gaps: hintIssues, coverage_certified: false,
        outstanding: unresolvedConcerns(ledger).map(item => item.id),
        review_ref: captured.review_ref, review_cycle: captured.review_cycle };
      changed = true;
    } else {
      // The atomic receipt is exclusively a successful known-source collection.
      ledger.checkpoint.reconciliation = {
        event_id: event.event_id, invocation_key: checkpointMode ? pending.invocation_key : null,
        completed: true, collection_status: 'complete', sessions_scanned: sessionsScanned,
        completed_at: new Date().toISOString(), scan_issue_count: 0, dispatch_gap_count: 0
      };
      if (checkpointMode) ledger.pending_review = {
        ...pending, state: 'acknowledged', review_cycle: event.review_cycle,
        event_id: event.event_id, review_ref: event.review_ref, review_sha256: event.review_sha256
      };
      result = { status: 'reconciled', mode: runtime.execution?.advisor_reconciliation?.mode || 'observe',
        event_id: event.event_id, collection: ledger.checkpoint.collection,
        coverage_certified: false, scan_issues: [], dispatch_gaps: [],
        outstanding: unresolvedConcerns(ledger).map(item => item.id),
        review_ref: captured.review_ref, review_cycle: captured.review_cycle };
      changed = true;
    }
  } else if (command === 'decide') {
    if (!flags.decision) throw new Error('--decision required for decide');
    result = applyConcernDisposition(root, ledger, JSON.parse(fs.readFileSync(path.resolve(flags.decision), 'utf8')));
    changed = true;
  } else if (command === 'collect') {
    // Explicit operator recovery only; never called from session_stop.
    collect(ledger, { refreshAdvisorState: true });
    const receipt = ledger.checkpoint?.reconciliation;
    if (receipt) receipt.invalidated = 'manual_collect';
    const runtime = (() => { try { return loadWorkflowRuntime(root, ledger.workflow_id); } catch { return null; } })();
    if (runtime?.execution?.advisor_reconciliation?.mode === 'checkpoint' &&
        ledger.pending_review?.state === 'acknowledged' &&
        receipt?.event_id === ledger.pending_review.event_id &&
        receipt?.invocation_key === ledger.pending_review.invocation_key) {
      // The explicit recovery command reopens exactly the current known review.
      // No new invocation or receipt is fabricated by this diagnostic scan.
      ledger.pending_review.state = 'pending';
    }
    result = { status: 'collection_diagnostic', mode: runtime?.execution?.advisor_reconciliation?.mode || 'observe',
      collection: { status: ledger.scan.issues.length ? 'incomplete' : 'not_reconciled',
        known_gaps: [...ledger.scan.issues] }, coverage_certified: false,
      scan_issues: [...ledger.scan.issues] };
    changed = true;
  }
  if (changed) saveLedger(root, ledger);
  if (result) {
    // Report failures are diagnostic only once the authoritative ledger write commits.
    let report = null;
    if (['reconcile', 'review', 'decide', 'collect'].includes(command)) {
      try { report = writeAdvisorReconciliationHtmlReport(root, ledger.workflow_id); }
      catch (error) { report = { report_ref: advisorReportRef(ledger.workflow_id),
        report_status: 'failed', report_error: error.message }; }
    }
    return { workflow_id: ledger.workflow_id, ...result, ...(report || {}) };
  }

  const currentRuntime = (() => { try { return loadWorkflowRuntime(root, ledger.workflow_id); } catch { return null; } })();
  const mode = currentRuntime?.execution?.advisor_reconciliation?.mode || 'observe';
  const collection = ledger.checkpoint?.collection
    ? { ...ledger.checkpoint.collection }
    : { status: 'unverified', known_gaps: [...(ledger.scan?.issues || [])] };
  if (command === 'check' && mode === 'enforce') {
    return { workflow_id: ledger.workflow_id, mode, collection, coverage_certified: false,
      ...completionVerdict(root, ledger, currentRuntime), concern_count: ledger.concerns.length };
  }
  if (command === 'check' && mode === 'checkpoint') {
    return { workflow_id: ledger.workflow_id, mode, collection, coverage_certified: false,
      ...checkpointVerdict(root, ledger, currentRuntime), concern_count: ledger.concerns.length };
  }
  const assessment = assess(ledger);
  let review_issues = [];
  try { review_issues = reviewCheckpointIssues(root, ledger, loadWorkflowRuntime(root, ledger.workflow_id)); }
  catch (e) { review_issues = [`checkpoint_unavailable:${e.message}`]; }
  const remaining = unresolvedConcerns(ledger);
  // Batch B still cannot certify live OMP lineage/settlement, even with a current review.
  const status = review_issues.length ? 'stale' : assessment.status;
  const base = { workflow_id: ledger.workflow_id, mode, collection, coverage_certified: false,
    status, problems: [...assessment.problems, ...review_issues], outstanding: remaining.map(x => x.id),
    concern_count: ledger.concerns.length };
  if (command === 'summary') base.concerns = ledger.concerns.map(c => ({ id: c.id, severity: c.severity, target: c.target, issue: c.issue, status: c.status, sources: c.source_refs.length, revalidation_needed: Boolean(c.resolution?.needs_revalidation) }));
  return base;
}
if (process.argv[1] && path.resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  try {
    const value = run(process.argv.slice(2));
    process.stdout.write(JSON.stringify(value, null, 2) + '\n');
    if ((process.argv[2] === 'check' && value.status !== 'pass') ||
        (['reconcile', 'review'].includes(process.argv[2]) &&
          value.status === 'collection_incomplete')) process.exitCode = 3;
  } catch (error) { console.error(`advisor-reconcile: ${error.message}`); process.exitCode = 2; }
}
