import type { ExtensionAPI } from "@oh-my-pi/pi-coding-agent";
import { fileURLToPath } from "node:url";

const script = fileURLToPath(new URL("../../../.agents/skills/self/skills-discovery/scripts/build_skill_map.py", import.meta.url));

export default function (pi: ExtensionAPI) {
  pi.on("session_start", async (_event, ctx) => {
    try {
      // Try python3 first, fall back to python on Windows
      let pythonCmd = "python3";
      try {
        await pi.exec("python3", ["--version"], { cwd: ctx.cwd });
      } catch {
        pythonCmd = "python";
      }

      const result = await pi.exec(pythonCmd, [script], { cwd: ctx.cwd });
      const loaded = result.code === 0;
      
      if (loaded) {
        ctx.ui.notify("Skill map loaded", "info");
      } else {
        const errorMsg = result.stderr || result.stdout || "Unknown error";
        ctx.ui.notify(`Skill map failed to load: ${errorMsg}`, "error");
      }
    } catch (error) {
      const errorMsg = error instanceof Error ? error.message : String(error);
      ctx.ui.notify(`Skill map failed to load: ${errorMsg}`, "error");
    }
  });
}
