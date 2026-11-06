import { test, expect } from "bun:test";
import { spawnSync } from "node:child_process";
import { createHash } from "node:crypto";
import { readFileSync, writeFileSync, mkdtempSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import { join, resolve } from "node:path";

const repoRoot = resolve(import.meta.dir, "../..");
const configPath = join(repoRoot, ".omp", "config.yml");
const projectConfig = readFileSync(configPath, "utf8");

const agents = [
  "req_analyzer",
  "explorer",
  "thinker",
  "planner",
  "implementer",
  "tester",
  "code_reviewer",
  "uiux_designer",
];

const adapterProfiles = {
  req_analyzer: { role: "analyze", profile: "read_only" },
  explorer: { role: "explore", profile: "read_only" },
  thinker: { role: "thinker", profile: "read_only" },
  planner: { role: "plan", profile: "writer" },
  implementer: { role: "implement", profile: "writer" },
  tester: { role: "test", profile: "writer" },
  code_reviewer: { role: "review", profile: "return_only" },
  uiux_designer: { role: "design", profile: "read_only" },
};

function parseModelRoles(source) {
  const roles = {};
  let inBlock = false;
  for (const line of source.split(/\r?\n/)) {
    if (!inBlock) {
      if (line.trim() === "modelRoles:") inBlock = true;
      continue;
    }
    if (line && !/^\s/.test(line)) break;
    const match = line.match(/^\s{2}([A-Za-z_][\w-]*):\s*(.+?)\s*$/);
    if (match) roles[match[1]] = match[2].replace(/^["']|["']$/g, "");
  }
  return roles;
}

function hashFile(path) {
  return createHash("sha256").update(readFileSync(path)).digest("hex");
}

const modelRoles = parseModelRoles(projectConfig);
const roleNames = Object.keys(modelRoles);

const probe = [
  'export default function (pi) {',
  '  pi.on("session_start", async (_event, ctx) => {',
  `    const aliases = ${JSON.stringify(roleNames)};`,
  `    const selectors = ${JSON.stringify(modelRoles)};`,
  '    const aliasResolved = Object.fromEntries(aliases.map((role) => [role, ctx.models.resolve("@" + role)]));',
  '    const selectorResolved = Object.fromEntries(Object.entries(selectors).map(([role, selector]) => [role, ctx.models.resolve(selector)]));',
  '    const toolsRaw = pi.getAllTools();',
  '    const tools = Array.isArray(toolsRaw) ? toolsRaw : Object.values(toolsRaw ?? {});',
  '    console.log("OMP_COMPAT_PROBE=" + JSON.stringify({',
  '      aliasResolved: Object.fromEntries(Object.entries(aliasResolved).map(([key, model]) => [key, model ? { provider: model.provider, id: model.id, reasoning: model.reasoning } : null])),',
  '      selectorResolved: Object.fromEntries(Object.entries(selectorResolved).map(([key, model]) => [key, model ? { provider: model.provider, id: model.id, reasoning: model.reasoning } : null])),',
  '      taskTools: tools.filter((tool) => /task/i.test(tool.name ?? "")).map((tool) => ({ name: tool.name, description: tool.description })),',
  '      agent: ctx.agent,',
  '    }));',
  '    ctx.shutdown();',
  '  });',
  '}',
].join("\n");

function ompAvailable() {
  const result = spawnSync("omp", ["--version"], { encoding: "utf8", timeout: 5000 });
  return result.status === 0 && !result.error;
}

function runProbe() {
  const directory = mkdtempSync(join(tmpdir(), "omp-compat-test-"));
  const extension = join(directory, "probe.js");
  writeFileSync(extension, probe, "utf8");
  try {
    return spawnSync(
      "omp",
      [
        "--print",
        "--no-session",
        "--no-skills",
        "--no-rules",
        "--extension",
        extension,
      ],
      { cwd: repoRoot, encoding: "utf8", timeout: 15000 },
    );
  } finally {
    rmSync(directory, { recursive: true, force: true });
  }
}

test("project adapters preserve ownership and routing boundaries", () => {
  expect(roleNames).toContain("thinker");
  for (const spec of Object.values(adapterProfiles)) expect(modelRoles[spec.role]).toBeTruthy();

  expect(projectConfig).toContain("modelRoleStorage: project");
  expect(projectConfig).toMatch(/maxConcurrency:\s*[1-9]\d*/);
  expect(projectConfig).toContain("maxRecursionDepth: 2");
  expect(projectConfig).toContain("batch: true");
  expect(projectConfig).toContain("./.omp/extensions/nested-delegation-guard.mjs");
  expect(projectConfig).toMatch(/disabledAgents:\s+- task\s+- sonic/s);
  expect(projectConfig).toContain("./.omp/extensions/enforce-agent-boundaries.mjs");

  const gate = readFileSync(join(repoRoot, ".omp", "AGENTS.md"), "utf8");
  expect(gate).toContain("Mandatory child gate preflight");
  expect(gate).toContain("model-sensitive gate resolution");
  expect(gate).toContain(".agents/orchestration/ORCHESTRATOR.md");

  for (const [agent, spec] of Object.entries(adapterProfiles)) {
    const source = readFileSync(join(repoRoot, ".omp", "agents", \`\${agent}.md\`), "utf8");
    expect(source).toContain(\`.agents/agent_instructions/\${agent}.md\`);
    expect(source).toContain(\`model: "@\${spec.role}"\`);
    if (agent === "implementer") {
      expect(source).toMatch(/spawns:\s+\- explorer\s+\- worker\s+model:/);
    } else if (["planner", "code_reviewer"].includes(agent)) {
      expect(source).toMatch(/spawns:\s+- explorer\s+model:/);
    } else {
      expect(source).toContain("spawns: []");
    }

    const toolsBlock = source.match(/\ntools:\r?\n([\s\S]*?)\r?\nspawns:/)?.[1] ?? "";
    const actualTools = new Set(
      [...toolsBlock.matchAll(/^\s*-\s*(\S+)\s*$/gm)].map((match) => match[1]),
    );

    for (const tool of ["read", "grep", "glob", "yield"]) expect(actualTools.has(tool)).toBe(true);
    for (const tool of ["task", "spawn"]) expect(actualTools.has(tool)).toBe(false);

    if (spec.profile === "read_only") {
      for (const tool of ["bash", "edit", "write"]) expect(actualTools.has(tool)).toBe(false);
    } else if (spec.profile === "return_only") {
      expect(actualTools.has("bash")).toBe(true);
      for (const tool of ["edit", "write"]) expect(actualTools.has(tool)).toBe(false);
    } else {
      for (const tool of ["bash", "edit", "write"]) expect(actualTools.has(tool)).toBe(true);
    }
  }
});

const liveTest = ompAvailable() ? test : test.skip;

liveTest("installed OMP resolves project role aliases and exposes project agents", () => {
  const beforeConfigHash = hashFile(configPath);
  const result = runProbe();
  const afterConfigHash = hashFile(configPath);

  if (result.status !== 0) {
    console.error({
      status: result.status,
      signal: result.signal,
      error: result.error,
      stdout: result.stdout,
      stderr: result.stderr,
    });
  }

  expect(result.status).toBe(0);
  expect(result.error).toBeUndefined();
  expect(afterConfigHash).toBe(beforeConfigHash);

  const line = result.stdout
    .split(/\r?\n/)
    .find((entry) => entry.includes("OMP_COMPAT_PROBE="));
  expect(line).toBeDefined();

  const data = JSON.parse(
    line.slice(line.indexOf("OMP_COMPAT_PROBE=") + "OMP_COMPAT_PROBE=".length),
  );

  expect(data.agent?.kind).toBe("main");

  for (const role of roleNames) {
    expect(data.aliasResolved[role]).toBeTruthy();
    expect(data.selectorResolved[role]).toBeTruthy();
    expect(data.aliasResolved[role]).toEqual(data.selectorResolved[role]);
  }

  const descriptions = data.taskTools
    .map((tool) => \`\${tool.name} \${tool.description ?? ""}\`)
    .join(" ");
  for (const agent of agents) expect(descriptions).toContain(agent);
});
