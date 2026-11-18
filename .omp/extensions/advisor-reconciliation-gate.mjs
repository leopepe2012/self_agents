/** Observe-only OMP advisor reconciliation. No prompt injection or state transition. */
import { assess, collect, findBoundLedger, saveLedger } from '../../.agents/scripts/advisor-reconciliation-core.mjs';

export default function advisorReconciliationGate(pi) {
  pi.on('session_stop', async (_event, ctx) => {
    if (ctx?.agent?.kind !== 'main') return undefined;
    const sessionFile = ctx.sessionManager?.getSessionFile?.();
    if (!sessionFile || !ctx.cwd) return undefined;
    try {
      const ledger = findBoundLedger(ctx.cwd, sessionFile);
      if (!ledger) return undefined;
      collect(ledger);
      saveLedger(ctx.cwd, ledger);
      const result = assess(ledger);
      if (result.outstanding.length || result.problems.length) {
        console.warn(`advisor-reconciliation [observe] ${ledger.workflow_id}: ${result.status}; ${result.outstanding.length} material unresolved; ${result.problems.length} coverage issues`);
      }
    } catch (error) {
      console.warn(`advisor-reconciliation [observe] failure: ${error.message}`);
    }
    return undefined;
  });
}