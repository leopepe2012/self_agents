#!/usr/bin/env node
/** CLI over the same engine used by the OMP observer extension. */
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { assess, collect, loadLedger, registerInventory, saveLedger } from './advisor-reconciliation-core.mjs';

export function run(argv) {
  const [command, ...args] = argv;
  const flags = {};
  for (let i = 0; i < args.length; i += 2) {
    if (!args[i]?.startsWith('--') || !args[i + 1]) throw new Error('expected --key value pairs');
    flags[args[i].slice(2)] = args[i + 1];
  }
  if (!['register', 'collect', 'check', 'summary'].includes(command)) throw new Error('usage: advisor-reconcile.mjs register|collect|check|summary --root PATH --workflow-id ID [--inventory FILE]');
  if (!flags.root || !flags['workflow-id']) throw new Error('--root and --workflow-id required');
  const root = path.resolve(flags.root);
  const ledger = loadLedger(root, flags['workflow-id']);
  if (command === 'register') {
    if (!flags.inventory) throw new Error('--inventory required for register');
    registerInventory(ledger, JSON.parse(fs.readFileSync(path.resolve(flags.inventory), 'utf8')));
    saveLedger(root, ledger);
    return { status: 'registered_unverified', workflow_id: ledger.workflow_id };
  }
  if (command === 'collect') { collect(ledger); saveLedger(root, ledger); }
  const result = assess(ledger);
  if (command === 'summary') return { workflow_id: ledger.workflow_id, ...result, concerns: ledger.concerns.map(c => ({ id: c.id, severity: c.severity, target: c.target, issue: c.issue, status: c.status, sources: c.source_refs.length })) };
  return { workflow_id: ledger.workflow_id, ...result, concern_count: ledger.concerns.length };
}
if (process.argv[1] && path.resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  try { const value = run(process.argv.slice(2)); process.stdout.write(JSON.stringify(value, null, 2) + '\n'); if (value.status === 'incomplete' && process.argv[2] === 'check') process.exitCode = 3; }
  catch (error) { console.error(`advisor-reconcile: ${error.message}`); process.exitCode = 2; }
}