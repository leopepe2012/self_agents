/**
 * First-prompt OMP entry-routing reminder.
 *
 * The repository policy lives in .omp/WORKFLOW_ROUTER.md. This extension is
 * behavioral hardening only: it reminds the top-level agent to apply that
 * policy once per extension runtime and never selects an execution mode itself.
 *
 * OMP 18.3.2+ exposes ctx.agent to project extensions. Fail closed when agent
 * identity is unavailable so the reminder is never injected into an unknown
 * child context.
 */

export const WORKFLOW_BOOTSTRAP_MESSAGE = `OMP ENTRY ROUTING REQUIRED

This is the first top-level user request in the current OMP runtime.

Before acting, apply .omp/WORKFLOW_ROUTER.md and choose the lightest valid entry mode:
- DIRECT
- CLARIFICATION
- WORKFLOW

Do not load the full workflow orchestrator unless WORKFLOW is selected.
DIRECT does not relax project gates, mutation ownership, authorization scope, or escalation rules.
If DIRECT discovers material uncertainty, risk, or scope growth, stop before out-of-scope mutation and re-route.
The router policy is authoritative; this reminder does not select a mode or create workflow state.`;

function booleanField(agent, names) {
  for (const name of names) {
    if (typeof agent?.[name] === "boolean") return agent[name];
  }
  return undefined;
}

function numberField(agent, names) {
  for (const name of names) {
    if (typeof agent?.[name] === "number") return agent[name];
  }
  return undefined;
}

/**
 * OMP 18.3.2+ reports top-level/subagent identity plus task depth in ctx.agent.
 * Keep this helper tolerant of minor field-name variation across OMP releases,
 * but never guess "top-level" from a missing identity object.
 */
export function isTopLevelAgent(agent) {
  if (!agent || typeof agent !== "object") return false;

  // OMP 18.3.2+ defines kind as the authoritative discriminator. In
  // particular, spawned sessions such as /tan may be kind="sub" at depth 0,
  // so depth alone must never override an explicit kind.
  if (agent.kind === "main") return true;
  if (agent.kind === "sub") return false;

  // Compatibility fallbacks keep the hook tolerant of nearby runtime shapes
  // while remaining fail-closed when identity cannot be established.
  const isTopLevel = booleanField(agent, ["isTopLevel", "topLevel"]);
  if (isTopLevel !== undefined) return isTopLevel;

  const isSubagent = booleanField(agent, ["isSubagent", "subagent"]);
  if (isSubagent !== undefined) return !isSubagent;

  const taskDepth = numberField(agent, ["taskDepth", "depth"]);
  if (taskDepth !== undefined) return taskDepth === 0;

  if ("parentId" in agent || "parentAgentId" in agent) {
    const parentId = agent.parentId ?? agent.parentAgentId;
    return parentId == null || parentId === "";
  }

  return false;
}

export function createBootstrapMessage() {
  return {
    customType: "omp-workflow-bootstrap-reminder",
    content: WORKFLOW_BOOTSTRAP_MESSAGE,
    display: false,
    details: {
      policy: ".omp/WORKFLOW_ROUTER.md",
      modes: ["DIRECT", "CLARIFICATION", "WORKFLOW"],
    },
  };
}

export default function workflowBootstrapReminder(pi) {
  let injected = false;

  pi.on("before_agent_start", async (_event, ctx) => {
    if (injected) return undefined;
    if (!isTopLevelAgent(ctx?.agent)) return undefined;

    injected = true;

    return {
      message: createBootstrapMessage(),
    };
  });
}
