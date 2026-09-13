import type { ExtensionAPI } from "@oh-my-pi/pi-coding-agent";
import { fileURLToPath } from "node:url";

const script = fileURLToPath(new URL("../../.agents/skills/self/skills-discovery/scripts/build_skill_map.py", import.meta.url));

export default function (pi: ExtensionAPI) {
  pi.on("session_start", async (_event, ctx) => {
    try {
      const result = await pi.exec("python3", [script], { cwd: ctx.cwd });
      const loaded = result.code === 0;
      ctx.ui.notify(loaded ? "Skill map loaded" : "Skill map failed to load", loaded ? "info" : "error");
    } catch {
      ctx.ui.notify("Skill map failed to load", "error");
    }
  });
}
