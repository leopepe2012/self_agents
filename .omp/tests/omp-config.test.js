import { test, expect } from "bun:test";
import { spawnSync } from "node:child_process";
import { createHash } from "node:crypto";
import { homedir, tmpdir } from "node:os";
import { mkdtempSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { join, resolve } from "node:path";

const repoRoot = resolve(import.meta.dir, "../..");
const agents = [
  "req_analyzer",
  "explorer",
  "planner",
  "implementer",
  "tester",
  "code_reviewer",
  "uiux_designer",
];
const roles = ["default", "advisor", "analyze", "explore", "plan", "implement", "test", "review", "design"];
const expectedRoleModels = {
  default: { provider: "anthropic", id: "claude-opus-5" },
  advisor: { provider: "openai-codex", id: "gpt-5.6-sol" },
  analyze: { provider: "anthropic", id: "claude-opus-5" },
  explore: { provider: "openai-codex", id: "gpt-5.6-terra" },
  plan: { provider: "anthropic", id: "claude-opus-5" },
  implement: { provider: "anthropic", id: "claude-sonnet-5" },
  test: { provider: "openai-codex", id: "gpt-5.6-terra" },
  review: { provider: "openai-codex", id: "gpt-5.6-sol" },
  design: { provider: "anthropic", id: "claude-sonnet-5" },
};
const selectors = [
  "anthropic/claude-opus-5:medium",
  "anthropic/claude-opus-5:high",
  "anthropic/claude-sonnet-5:medium",
  "anthropic/claude-sonnet-5:high",
  "openai-codex/gpt-5.6-terra:high",
  "openai-codex/gpt-5.6-sol:medium",
  "openai-codex/gpt-5.6-sol:high",
  "openai-codex/gpt-5.6-luna:max",
];
const taskDescriptionNeedles = [...agents, "spawn"];
const adapterSpecs = {
  req_analyzer: { role: "analyze", readOnly: true },
  explorer: { role: "explore", readOnly: true },
  planner: { role: "plan", readOnly: false },
  implementer: { role: "implement", readOnly: false },
  tester: { role: "test", readOnly: false },
  code_reviewer: { role: "review", readOnly: false },
  uiux_designer: { role: "design", readOnly: true },
};

const probe = String.raw`export default function (pi) {
  pi.on("session_start", async (_event, ctx) => {
    const aliases = ${JSON.stringify(roles)};
    const selectors = ${JSON.stringify(selectors)};
    const resolved = Object.fromEntries([...aliases.map((role) => ["@" + role, ctx.models.resolve("@" + role)]), ...selectors.map((selector) => [selector, ctx.models.resolve(selector)])]);
    const listed = await ctx.models.list();
    const allTools = pi.getAllTools();
    const tools = Array.isArray(allTools) ? allTools : Object.values(allTools ?? {});
    console.log("OMP_CONFIG_PROBE=" + JSON.stringify({
      resolved: Object.fromEntries(Object.entries(resolved).map(([key, model]) => [key, model ? { provider: model.provider, id: model.id, reasoning: model.reasoning } : null])),
      listedCount: Array.isArray(listed) ? listed.length : -1,
      taskTools: tools.filter((tool) => /task/i.test(tool.name ?? "")).map((tool) => ({ name: tool.name, description: tool.description })),
    }));
    ctx.shutdown();
  });
}`;

function runProbe() {
  const directory = mkdtempSync(join(tmpdir(), "omp-config-test-"));
  const extension = join(directory, "probe.js");
  writeFileSync(extension, probe, "utf8");
  try {
    return spawnSync("omp", [
      "--print",
      "--no-session",
      "--no-skills",
      "--no-rules",
      "--no-extensions",
      "--extension",
      extension,
      "--max-time=5s",
    ], { cwd: repoRoot, encoding: "utf8", timeout: 15000 });
  } finally {
    rmSync(directory, { recursive: true, force: true });
  }
}

function globalConfigHash() {
  return createHash("sha256")
    .update(readFileSync(join(homedir(), ".omp", "agent", "config.yml")))
    .digest("hex")
    .toUpperCase();
}

test("native OMP adapters resolve roles and expose the approved task surface", () => {
  const beforeGlobalConfigHash = globalConfigHash();
  const result = runProbe();
  const afterGlobalConfigHash = globalConfigHash();
  if (result.status !== 0) console.error({ status: result.status, signal: result.signal, error: result.error, stdout: result.stdout, stderr: result.stderr });
  expect(result.status).toBe(0);
  expect(result.error).toBeUndefined();

  const line = result.stdout.split(/\r?\n/).find((entry) => entry.includes("OMP_CONFIG_PROBE="));
  expect(line).toBeDefined();
  const data = JSON.parse(line.slice(line.indexOf("OMP_CONFIG_PROBE=") + "OMP_CONFIG_PROBE=".length));

  for (const role of roles) expect(data.resolved[`@${role}`]).toMatchObject(expectedRoleModels[role]);
  for (const selector of selectors) expect(data.resolved[selector]).toBeTruthy();
  expect(data.listedCount).toBeGreaterThan(0);
  expect(afterGlobalConfigHash).toBe(beforeGlobalConfigHash);

  if (!data.taskTools.length) console.error("OMP probe task tools:", JSON.stringify(data));
  const descriptions = data.taskTools.map((tool) => `${tool.name} ${tool.description ?? ""}`).join(" ");
  for (const needle of taskDescriptionNeedles) expect(descriptions).toContain(needle);
});

test("project adapters keep the approved ownership and routing boundaries", () => {
  const config = readFileSync(join(repoRoot, ".omp", "config.yml"), "utf8");
  expect(config).toContain("modelRoleStorage: project");
  expect(config).toContain("maxConcurrency: 2");
  expect(config).toContain("maxRecursionDepth: 1");
  expect(config).toMatch(/disabledAgents:\s+- task\s+- sonic/s);

  const gate = readFileSync(join(repoRoot, ".omp", "AGENTS.md"), "utf8");
  expect(gate).toContain(".agents/orchestration/ORCHESTRATOR.md");
  expect(gate).toContain("report the missing guide as a warning, not a hard failure");
  expect(gate).not.toMatch(/[A-Z]:[\\/]/);

  for (const [agent, spec] of Object.entries(adapterSpecs)) {
    const source = readFileSync(join(repoRoot, ".omp", "agents", `${agent}.md`), "utf8");
    expect(source).toContain(`.agents/agent_instructions/${agent}.md`);
    expect(source).toContain("report the missing shared file as a warning, not a hard failure");
    expect(source).toContain(`model: "@${spec.role}"`);
    expect(source).toContain("spawns: []");
    const toolsBlock = source.match(/\ntools:\r?\n([\s\S]*?)\r?\nspawns:/)?.[1] ?? "";
    const actualTools = [...toolsBlock.matchAll(/^\s*-\s*(\S+)\s*$/gm)].map((match) => match[1]);
    for (const tool of ["read", "grep", "glob", "yield"]) expect(actualTools).toContain(tool);
    for (const tool of ["task", "spawn"]) expect(actualTools).not.toContain(tool);
    if (spec.readOnly) {
      for (const tool of ["bash", "edit", "write", "lsp"]) expect(actualTools).not.toContain(tool);
    } else {
      for (const tool of ["bash", "edit", "write"]) expect(actualTools).toContain(tool);
    }
  }
});
