import { createProjectGateBootstrap } from "../../.agents/scripts/project-gate-bootstrap.mjs";

function confirmedImplementer(agent) {
  return agent?.kind === "sub" && agent?.name === "implementer";
}

export default function projectGateBootstrap(pi) {
  let injected = false;
  pi.on("before_agent_start", async (_event, ctx) => {
    if (injected) return undefined;
    if (ctx?.agent?.kind === "sub" && !ctx.agent.name) {
      console.warn("project-gate-bootstrap: unknown OMP child identity; bootstrap skipped");
      return undefined;
    }
    if (!confirmedImplementer(ctx?.agent)) return undefined;
    const result = await createProjectGateBootstrap({ runtime: "omp", role: "implementer", workspace: ctx.cwd });
    injected = true;
    return { message: { customType: "omp-project-gate-bootstrap", content: result.context, display: false } };
  });
}
