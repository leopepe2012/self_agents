/** Observe-only OMP advisor reconciliation. Never owns transitions or terminal decisions. */
import {
  assess, collect, findBoundLedger, saveLedger, loadWorkflowRuntime,
  reviewCheckpointIssues, unresolvedConcerns
} from '../../.agents/scripts/advisor-reconciliation-core.mjs';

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
      let checkpointIssues = [];
      try { checkpointIssues = reviewCheckpointIssues(ctx.cwd, ledger, loadWorkflowRuntime(ctx.cwd, ledger.workflow_id)); }
      catch (error) { checkpointIssues = [`checkpoint_unavailable:${error.message}`]; }
      const open = unresolvedConcerns(ledger);
      if (open.length || result.problems.length || checkpointIssues.length) {
        console.warn(`advisor-reconciliation [observe] ${ledger.workflow_id}: ${open.length} material unresolved, ${result.problems.length} coverage gaps, ${checkpointIssues.length} review-checkpoint issues`);
      }
    } catch (error) {
      console.warn(`advisor-reconciliation [observe] failure: ${error.message}`);
    }
    return undefined;
  });
}
