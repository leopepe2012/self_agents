#!/usr/bin/env node
/** Batch B: workflow-bound CLI over the single OMP observer/collector engine. */
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import {
  assess, collect, loadLedger, registerInventory, saveLedger,
  loadWorkflowRuntime, markAcceptedReview, reviewCheckpointIssues,
  syncAcceptedDispatchHints, applyConcernDisposition, unresolvedConcerns
} from './advisor-reconciliation-core.mjs';

const commands = ['register', 'sync-dispatches', 'review', 'decide', 'collect', 'check', 'summary'];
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
  } else if (command === 'review') {
    const runtime = loadWorkflowRuntime(root, ledger.workflow_id);
    result = markAcceptedReview(root, ledger, runtime);
    // New artifacts are checkpoint triggers, but collection still needs independent coverage.
    collect(ledger);
    changed = true;
  } else if (command === 'decide') {
    if (!flags.decision) throw new Error('--decision required for decide');
    result = applyConcernDisposition(root, ledger, JSON.parse(fs.readFileSync(path.resolve(flags.decision), 'utf8')));
    changed = true;
  } else if (command === 'collect') {
    collect(ledger);
    changed = true;
  }
  if (changed) saveLedger(root, ledger);
  if (result) return { workflow_id: ledger.workflow_id, ...result };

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
