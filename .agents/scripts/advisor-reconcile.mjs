#!/usr/bin/env node
/** One-shot, review-event-bound CLI. No background/session-stop collection. */
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { completionVerdict, checkpointVerdict, workspaceFingerprint } from './advisor-reconciliation-enforcement.mjs';
import {
  assess, collect, loadLedger, registerInventory, saveLedger,
  loadWorkflowRuntime, currentReviewEvent, markAcceptedReview, reviewCheckpointIssues,
  syncAcceptedDispatchHints, applyConcernDisposition, unresolvedConcerns
} from './advisor-reconciliation-core.mjs';

const commands = ['register', 'sync-dispatches', 'reconcile', 'review', 'decide', 'collect', 'check', 'summary'];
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
  if (!flags.root || !flags['workflow-id']) throw new Error('--root and --workflow-id required');
  const root = path.resolve(flags.root);
  const ledger = loadLedger(root, flags['workflow-id']);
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
          previous.invocation_key === pending.invocation_key))) {
      return { workflow_id: ledger.workflow_id, status: 'already_reconciled', event_id: event.event_id,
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
    collect(ledger);
    try { ledger.checkpoint.workspace_fingerprint = workspaceFingerprint(root); delete ledger.checkpoint.workspace_fingerprint_error; }
    catch (error) { ledger.checkpoint.workspace_fingerprint = null; ledger.checkpoint.workspace_fingerprint_error = error.message; }
    // A completed *run* is not a coverage/settlement attestation. The event
    // receipt is immutable until the next review event or explicit recovery.
    ledger.checkpoint.reconciliation = {
      event_id: event.event_id, invocation_key: checkpointMode ? pending.invocation_key : null,
      completed: true, completed_at: new Date().toISOString(),
      scan_issue_count: ledger.scan.issues.length, dispatch_gap_count: dispatchSync.gaps?.length || 0
    };
    // Marker and receipt share the same optimistic-lock/atomic ledger write.
    // A failed save leaves the native obligation pending and retryable.
    if (checkpointMode) ledger.pending_review = {
      ...pending, state: 'acknowledged', review_cycle: event.review_cycle,
      event_id: event.event_id, review_ref: event.review_ref, review_sha256: event.review_sha256
    };
    result = { status: 'reconciled', event_id: event.event_id, scan_issues: [...ledger.scan.issues],
      dispatch_gaps: dispatchSync.gaps || [], outstanding: unresolvedConcerns(ledger).map(c => c.id),
      review_ref: captured.review_ref, review_cycle: captured.review_cycle };
    changed = true;
  } else if (command === 'decide') {
    if (!flags.decision) throw new Error('--decision required for decide');
    result = applyConcernDisposition(root, ledger, JSON.parse(fs.readFileSync(path.resolve(flags.decision), 'utf8')));
    changed = true;
  } else if (command === 'collect') {
    // Manual diagnostic/recovery only; never called from session_stop.
    collect(ledger);
    if (ledger.checkpoint?.reconciliation) ledger.checkpoint.reconciliation.invalidated = 'manual_collect';
    changed = true;
  }
  if (changed) saveLedger(root, ledger);
  if (result) return { workflow_id: ledger.workflow_id, ...result };

  const currentRuntime = (() => { try { return loadWorkflowRuntime(root, ledger.workflow_id); } catch { return null; } })();
  if (command === 'check' && currentRuntime?.execution?.advisor_reconciliation?.mode === 'enforce') {
    return { workflow_id: ledger.workflow_id, ...completionVerdict(root, ledger, currentRuntime), concern_count: ledger.concerns.length };
  }
  if (command === 'check' && currentRuntime?.execution?.advisor_reconciliation?.mode === 'checkpoint') {
    return { workflow_id: ledger.workflow_id, ...checkpointVerdict(root, ledger, currentRuntime), concern_count: ledger.concerns.length };
  }
  const assessment = assess(ledger);
  let review_issues = [];
  try { review_issues = reviewCheckpointIssues(root, ledger, loadWorkflowRuntime(root, ledger.workflow_id)); }
  catch (e) { review_issues = [`checkpoint_unavailable:${e.message}`]; }
  const remaining = unresolvedConcerns(ledger);
  // Batch B still cannot certify live OMP lineage/settlement, even with a current review.
  const status = review_issues.length ? 'stale' : assessment.status;
  const base = { workflow_id: ledger.workflow_id, status, problems: [...assessment.problems, ...review_issues], outstanding: remaining.map(x => x.id), concern_count: ledger.concerns.length };
  if (command === 'summary') base.concerns = ledger.concerns.map(c => ({ id: c.id, severity: c.severity, target: c.target, issue: c.issue, status: c.status, sources: c.source_refs.length, revalidation_needed: Boolean(c.resolution?.needs_revalidation) }));
  return base;
}
if (process.argv[1] && path.resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  try {
    const value = run(process.argv.slice(2));
    process.stdout.write(JSON.stringify(value, null, 2) + '\n');
    if (process.argv[2] === 'check' && value.status !== 'pass') process.exitCode = 3;
  } catch (error) { console.error(`advisor-reconcile: ${error.message}`); process.exitCode = 2; }
}
