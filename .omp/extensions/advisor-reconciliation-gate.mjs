/** Read-only terminal verifier. Reconciliation runs ONCE from the accepted reviewer result. */
import { findBoundLedger, loadWorkflowRuntime } from '../../.agents/scripts/advisor-reconciliation-core.mjs';
import { completionVerdict } from '../../.agents/scripts/advisor-reconciliation-enforcement.mjs';

export default function advisorReconciliationGate(pi) {
  pi.on('session_stop', async (_event, ctx) => {
    if (ctx?.agent?.kind !== 'main') return undefined;
    const sessionFile = ctx.sessionManager?.getSessionFile?.();
    if (!sessionFile || !ctx.cwd) return undefined;
    let terminalEnforce = false;
    try {
      const ledger = findBoundLedger(ctx.cwd, sessionFile);
      if (!ledger) return undefined; // Unbound / DIRECT session: no observer work.
      const runtime = loadWorkflowRuntime(ctx.cwd, ledger.workflow_id);
      terminalEnforce = runtime.execution?.advisor_reconciliation?.mode === 'enforce' &&
        (runtime.status === 'completed' || runtime.current_state === 'COMPLETED');
      if (!terminalEnforce) return undefined; // Not a reviewer-completion trigger.
      // Read-only: no collect(), no saveLedger(), no repeated reconciliation.
      const verdict = completionVerdict(ctx.cwd, ledger, runtime);
      if (verdict.status !== 'pass') return {
        decision: 'block',
        reason: `Advisor reconciliation ${verdict.status}: ${[...verdict.problems, ...verdict.outstanding].slice(0, 6).join(', ') || 'unverified'}. Inspect the persisted review-event receipt.`
      };
    } catch (error) {
      console.warn(`advisor-reconciliation terminal check failure: ${error.message}`);
      if (terminalEnforce) return { decision: 'block', reason: `Advisor reconciliation terminal verification unavailable: ${error.message}` };
    }
    return undefined;
  });
}
