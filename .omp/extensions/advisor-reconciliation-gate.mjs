/** V3.1: native reviewer completion observation + existing read-only terminal guard.
 * This stage only records an obligation; CLI acknowledgement and guards follow in stages 2/3.
 */
import {
  findBoundLedger, loadLedger, loadWorkflowRuntime, recordReviewerLifecycle, saveLedger
} from '../../.agents/scripts/advisor-reconciliation-core.mjs';
import { completionVerdict } from '../../.agents/scripts/advisor-reconciliation-enforcement.mjs';

const REVIEW_STATES = new Set(['CODE_REVIEW', 'DIFF_REVIEW', 'RE_REVIEW']);
const targetsReviewer = input => input?.agent === 'code_reviewer' ||
  (Array.isArray(input?.tasks) && input.tasks.some(task => task?.agent === 'code_reviewer'));

export default function advisorReconciliationGate(pi) {
  // Session-local correlation, not a global name/time-based guess. Lifecycle bus has no ctx.
  const reviewerCalls = new Map();
  pi.on('tool_call', (event, ctx) => {
    if (ctx?.agent?.kind !== 'main' || event?.toolName !== 'task' || !targetsReviewer(event.input)) return undefined;
    if (typeof event.toolCallId !== 'string' || !event.toolCallId.trim()) {
      console.warn('advisor-reconciliation: reviewer_dispatch_identity_unknown');
      return undefined;
    }
    const mainFile = ctx.sessionManager?.getSessionFile?.();
    if (!mainFile || !ctx.cwd) {
      console.warn('advisor-reconciliation: reviewer_workflow_binding_unknown');
      return undefined;
    }
    try {
      const ledger = findBoundLedger(ctx.cwd, mainFile);
      if (!ledger) throw new Error('main_session_not_registered');
      const runtime = loadWorkflowRuntime(ctx.cwd, ledger.workflow_id);
      if (runtime.status !== 'running' || !REVIEW_STATES.has(runtime.current_state))
        throw new Error('review_state_not_active');
      // Bounded to reviewer task calls; no transcript scans or persistent writes here.
      reviewerCalls.set(event.toolCallId, { root: ctx.cwd, workflowId: ledger.workflow_id, mainFile, reviewState: runtime.current_state, reviewCycle: runtime.execution?.review_cycle });
      if (reviewerCalls.size > 64) reviewerCalls.delete(reviewerCalls.keys().next().value);
    } catch (error) {
      console.warn(`advisor-reconciliation: reviewer_workflow_binding_unknown: ${error.message}`);
    }
    return undefined;
  });

  // Events are emitted on a shared bus; require the earlier verified main task tool-call identity.
  pi.events?.on?.('task:subagent:lifecycle', event => {
    if (event?.agent !== 'code_reviewer' || !['completed', 'failed', 'aborted'].includes(event.status)) return;
    const binding = reviewerCalls.get(event.parentToolCallId);
    if (!binding) {
      console.warn('advisor-reconciliation: reviewer_completion_unmatched_parent_call');
      return;
    }
    try {
      const ledger = findBoundLedger(binding.root, binding.mainFile);
      if (!ledger || ledger.workflow_id !== binding.workflowId) throw new Error('workflow_binding_changed');
      // A reviewer may finish after the orchestrator changes state. Keep its original dispatch state.
      const result = recordReviewerLifecycle(ledger, binding.reviewState, event, binding.reviewCycle);
      if (result.changed) saveLedger(binding.root, ledger);
      if (result.status === 'conflict' || result.status === 'failed')
        console.warn(`advisor-reconciliation: reviewer_${result.status} workflow=${binding.workflowId}`);
    } catch (error) {
      console.warn(`advisor-reconciliation: reviewer_marker_not_saved: ${error.message}`);
    }
  });

  pi.on('session_stop', async (_event, ctx) => {
    if (ctx?.agent?.kind !== 'main') return undefined;
    const sessionFile = ctx.sessionManager?.getSessionFile?.();
    if (!sessionFile || !ctx.cwd) return undefined;
    let terminalEnforce = false;
    try {
      const ledger = findBoundLedger(ctx.cwd, sessionFile);
      if (!ledger) return undefined;
      const runtime = loadWorkflowRuntime(ctx.cwd, ledger.workflow_id);
      terminalEnforce = runtime.execution?.advisor_reconciliation?.mode === 'enforce' &&
        (runtime.status === 'completed' || runtime.current_state === 'COMPLETED');
      if (!terminalEnforce) return undefined;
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
