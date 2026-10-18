import assert from "node:assert/strict";
import { createHash } from "node:crypto";
import { execFile } from "node:child_process";
import { existsSync } from "node:fs";
import {
  mkdtemp,
  mkdir,
  rm,
  symlink,
  writeFile,
} from "node:fs/promises";
import { tmpdir } from "node:os";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";
import { promisify } from "node:util";
import { spawn } from "node:child_process";
import test from "node:test";

const execFileAsync = promisify(execFile);
const repositoryRoot = resolve(dirname(fileURLToPath(import.meta.url)), "../..");
const modulePath = join(repositoryRoot, ".agents", "scripts", "project-gate-bootstrap.mjs");
const moduleAvailable = existsSync(modulePath);

function plannedModuleGuard(t) {
  if (!moduleAvailable) {
    t.skip("planned missing contract: .agents/scripts/project-gate-bootstrap.mjs");
    return false;
  }
  return true;
}

async function loadBuilder(t) {
  if (!plannedModuleGuard(t)) return null;
  const module = await import(`${pathToFileURL(modulePath).href}?test=${Date.now()}`);
  assert.equal(typeof module.createProjectGateBootstrap, "function");
  return module.createProjectGateBootstrap;
}

async function createFixture() {
  const root = await mkdtemp(join(tmpdir(), "implementer gate "));
  await execFileAsync("git", ["init", "--quiet", root], { windowsHide: true });
  await mkdir(join(root, ".codex"), { recursive: true });
  await mkdir(join(root, ".claude"), { recursive: true });
  await mkdir(join(root, ".omp"), { recursive: true });
  await mkdir(join(root, "nested", "child"), { recursive: true });
  await writeFile(join(root, "AGENTS.override.md"), "# Codex override gate\n", "utf8");
  await writeFile(join(root, "AGENTS.md"), "# Codex root gate\n", "utf8");
  await writeFile(join(root, "CLAUDE.md"), "# Claude root gate\n", "utf8");
  await writeFile(join(root, ".codex", "AGENTS.md"), "# Codex fallback gate\n", "utf8");
  await writeFile(join(root, ".claude", "CLAUDE.md"), "# Claude fallback gate\n", "utf8");
  await writeFile(join(root, ".omp", "AGENTS.md"), "# OMP native gate\n", "utf8");
  return root;
}

function digest(text) {
  return createHash("sha256").update(text, "utf8").digest("hex");
}

function assertContextMetadata(context, expected) {
  assert.equal(typeof context, "string");
  for (const value of Object.values(expected)) {
    const text = String(value);
    assert.ok(
      context.includes(text) || context.includes(text.replaceAll("/", "\\")),
      `context metadata missing ${text}`,
    );
  }
}

function runCli(args, input) {
  return new Promise((resolveResult, reject) => {
    const child = spawn(process.execPath, args, {
      cwd: repositoryRoot,
      windowsHide: true,
    });
    let stdout = "";
    let stderr = "";
    child.stdout.on("data", (chunk) => { stdout += chunk; });
    child.stderr.on("data", (chunk) => { stderr += chunk; });
    child.once("error", reject);
    child.once("close", (code, signal) => resolveResult({ code, signal, stdout, stderr }));
    child.stdin.end(input);
  });
}

test("planned shared bootstrap module exists before contract import", (t) => {
  assert.ok(
    moduleAvailable,
    "planned missing contract: .agents/scripts/project-gate-bootstrap.mjs",
  );
  if (!moduleAvailable) t.diagnostic("The shared module is intentionally absent before implementation.");
});

test("Codex gate precedence selects root override, root gate, then repository fallback", async (t) => {
  const createProjectGateBootstrap = await loadBuilder(t);
  if (!createProjectGateBootstrap) return;

  const root = await createFixture();
  t.after(() => rm(root, { recursive: true, force: true }));
  const workspace = join(root, "nested", "child");

  const override = await createProjectGateBootstrap({ runtime: "codex", role: "implementer", workspace });
  assert.equal(override.status, "injected");
  assertContextMetadata(override.context, {
    path: "AGENTS.override.md",
    mode: "read_original",
    hash: digest("# Codex override gate\n"),
  });

  await rm(join(root, "AGENTS.override.md"));
  const rootGate = await createProjectGateBootstrap({ runtime: "codex", role: "implementer", workspace });
  assert.equal(rootGate.status, "injected");
  assertContextMetadata(rootGate.context, { path: "AGENTS.md", hash: digest("# Codex root gate\n") });

  await rm(join(root, "AGENTS.md"));
  const fallback = await createProjectGateBootstrap({ runtime: "codex", role: "implementer", workspace });
  assert.equal(fallback.status, "injected");
  assertContextMetadata(fallback.context, {
    path: ".codex/AGENTS.md",
    hash: digest("# Codex fallback gate\n"),
  });
});

test("Claude and OMP use their bounded bootstrap gate paths", async (t) => {
  const createProjectGateBootstrap = await loadBuilder(t);
  if (!createProjectGateBootstrap) return;

  const root = await createFixture();
  t.after(() => rm(root, { recursive: true, force: true }));
  const workspace = join(root, "nested", "child");

  const claude = await createProjectGateBootstrap({ runtime: "claude", role: "implementer", workspace });
  assert.equal(claude.status, "injected");
  assertContextMetadata(claude.context, { path: "CLAUDE.md", hash: digest("# Claude root gate\n") });

  const omp = await createProjectGateBootstrap({ runtime: "omp", role: "implementer", workspace });
  assert.equal(omp.status, "injected");
  assertContextMetadata(omp.context, { path: ".omp/AGENTS.md", hash: digest("# OMP native gate\n") });
});

test("role matrix skips non-implementers and diagnoses unknown input", async (t) => {
  const createProjectGateBootstrap = await loadBuilder(t);
  if (!createProjectGateBootstrap) return;

  const root = await createFixture();
  t.after(() => rm(root, { recursive: true, force: true }));

  const tester = await createProjectGateBootstrap({ runtime: "codex", role: "tester", workspace: root });
  assert.equal(tester.status, "skipped");
  assert.equal(tester.context, null);

  const unknown = await createProjectGateBootstrap({ runtime: "codex", role: undefined, workspace: root });
  assert.equal(unknown.status, "diagnostic");
  assert.equal(unknown.context, null);
  assert.match(unknown.diagnostic ?? "", /role|identity|unknown/i);

  const invalidRuntime = await createProjectGateBootstrap({ runtime: "other", role: "implementer", workspace: root });
  assert.equal(invalidRuntime.status, "diagnostic");
  assert.equal(invalidRuntime.context, null);
});

test("confirmed implementer receives a nonblocking fallback when no gate resolves", async (t) => {
  const createProjectGateBootstrap = await loadBuilder(t);
  if (!createProjectGateBootstrap) return;

  const root = await mkdtemp(join(tmpdir(), "implementer empty gate "));
  t.after(() => rm(root, { recursive: true, force: true }));
  const result = await createProjectGateBootstrap({ runtime: "codex", role: "implementer", workspace: root });
  assert.equal(result.status, "fallback");
  assert.equal(typeof result.context, "string");
  assert.match(result.context, /preflight|gate|resolve/i);
});

test("CLI keeps stdout protocol JSON-only and injects implementer context", async (t) => {
  if (!plannedModuleGuard(t)) return;

  const root = await createFixture();
  t.after(() => rm(root, { recursive: true, force: true }));

  for (const [runtime, payload, expectContext] of [
    ["codex", { agent_type: "implementer", cwd: root }, true],
    ["claude", { agent_type: "tester", cwd: root }, false],
    ["codex", {}, false],
    ["codex", null, false],
  ]) {
    const result = await runCli([modulePath, "--runtime", runtime], `${JSON.stringify(payload)}\n`);
    assert.equal(result.code, 0, result.stderr);
    const protocol = JSON.parse(result.stdout);
    assert.equal(typeof protocol.hookSpecificOutput?.additionalContext, "string");
    if (expectContext) {
      assert.match(protocol.hookSpecificOutput.additionalContext, /PROJECT GATE BOOTSTRAP/);
      assert.match(protocol.hookSpecificOutput.additionalContext, /role: implementer/);
      assert.match(protocol.hookSpecificOutput.additionalContext, /bootstrap_gate_sha256:/);
    } else {
      assert.equal(protocol.hookSpecificOutput.additionalContext, "");
    }
    assert.equal(result.stdout.trim().startsWith("{"), true);
  }
});

test("gate symlinks resolving outside the child root are rejected", async (t) => {
  const createProjectGateBootstrap = await loadBuilder(t);
  if (!createProjectGateBootstrap) return;

  const root = await mkdtemp(join(tmpdir(), "implementer contained gate "));
  const outside = await mkdtemp(join(tmpdir(), "implementer outside gate "));
  t.after(() => Promise.all([
    rm(root, { recursive: true, force: true }),
    rm(outside, { recursive: true, force: true }),
  ]));
  const outsideGate = join(outside, "AGENTS.md");
  await writeFile(outsideGate, "# outside gate\n", "utf8");
  // AGENTS.md is a candidate path for the Codex selector. Pointing that
  // candidate outside the child root must produce a fail-open diagnostic;
  // using .codex/AGENTS.override.md would not exercise the bounded order.
  try {
    await symlink(outsideGate, join(root, "AGENTS.md"));
  } catch (error) {
    t.skip(`symlink capability unavailable: ${error.code ?? error.message}`);
    return;
  }

  const result = await createProjectGateBootstrap({ runtime: "codex", role: "implementer", workspace: root });
  assert.notEqual(result.status, "injected");
  assert.match(`${result.context ?? ""} ${result.diagnostic ?? ""}`, /outside|contain|root|realpath/i);
});
