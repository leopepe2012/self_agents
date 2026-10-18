#!/usr/bin/env node
/** Build compact, fail-open project-gate context for confirmed implementers. */
import { createHash } from "node:crypto";
import { access, realpath, readFile } from "node:fs/promises";
import { isAbsolute, join, relative, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { execFile } from "node:child_process";
import { promisify } from "node:util";

const execFileAsync = promisify(execFile);
const RUNTIMES = new Set(["codex", "claude", "omp"]);

async function fileExists(path) {
  try { await access(path); return true; } catch { return false; }
}

async function repositoryRoot(workspace) {
  if (!isAbsolute(workspace)) throw new Error("workspace must be an absolute child cwd");
  const cwd = resolve(workspace);
  try {
    const { stdout } = await execFileAsync("git", ["-C", cwd, "rev-parse", "--show-toplevel"], { windowsHide: true, timeout: 3000 });
    return realpath(stdout.trim());
  } catch {
    return realpath(cwd);
  }
}

function within(root, path) {
  const value = relative(root, path);
  return value === "" || (!value.startsWith("..") && !isAbsolute(value));
}

function candidates(runtime) {
  if (runtime === "codex") return ["AGENTS.override.md", "AGENTS.md", ".codex/AGENTS.md"];
  if (runtime === "claude") return ["CLAUDE.md", ".claude/CLAUDE.md"];
  return [".omp/AGENTS.md"];
}

function fallback(runtime, workspace, detail) {
  return {
    status: "fallback",
    context: `PROJECT GATE BOOTSTRAP\nstatus: fallback\nruntime: ${runtime}\nrole: implementer\nworkspace: ${workspace}\nResolve and read the applicable project gate and complete CONTEXT_GATE.md before task action.\n`,
    diagnostic: detail,
  };
}

export async function createProjectGateBootstrap({ runtime, role, workspace }) {
  if (!RUNTIMES.has(runtime)) return { status: "diagnostic", context: null, diagnostic: "unknown runtime" };
  if (typeof role !== "string" || !role.trim()) return { status: "diagnostic", context: null, diagnostic: "unknown role identity" };
  if (role.trim() !== "implementer") return { status: "skipped", context: null, diagnostic: null };
  if (typeof workspace !== "string" || !workspace.trim() || !isAbsolute(workspace)) return fallback(runtime, "not_found", "workspace must be an absolute child cwd");

  let root;
  try { root = await repositoryRoot(workspace); }
  catch (error) { return fallback(runtime, workspace, `workspace resolution failed: ${error.message}`); }

  for (const candidate of candidates(runtime)) {
    const path = join(root, candidate);
    if (!(await fileExists(path))) continue;
    let resolved;
    try { resolved = await realpath(path); }
    catch (error) { return fallback(runtime, root, `gate realpath failed: ${error.message}`); }
    if (!within(root, resolved)) return fallback(runtime, root, `gate resolves outside repository root: ${candidate}`);
    let content;
    try { content = await readFile(resolved, "utf8"); }
    catch (error) { return fallback(runtime, root, `gate read failed: ${error.message}`); }
    if (!content.trim()) continue;
    const hash = createHash("sha256").update(content, "utf8").digest("hex");
    return {
      status: "injected",
      context: [
        "PROJECT GATE BOOTSTRAP",
        "status: injected",
        `repository_root: ${root}`,
        `runtime: ${runtime}`,
        "role: implementer",
        `bootstrap_gate_path: ${resolved.replaceAll("\\", "/")}`,
        `bootstrap_gate_sha256: ${hash}`,
        "delivery_mode: read_original",
        "Before task action, read the original bootstrap gate at bootstrap_gate_path, then independently complete CONTEXT_GATE.md including authoritative/deeper instruction resolution.",
      ].join("\n") + "\n",
      diagnostic: null,
    };
  }
  return fallback(runtime, root, "no non-empty bounded bootstrap gate found");
}

async function main() {
  const runtimeIndex = process.argv.indexOf("--runtime");
  const runtime = runtimeIndex >= 0 ? process.argv[runtimeIndex + 1] : undefined;
  let input = "";
  for await (const chunk of process.stdin) input += chunk;
  let payload;
  try { payload = JSON.parse(input); }
  catch { payload = {}; }
  if (!payload || typeof payload !== "object" || Array.isArray(payload)) payload = {};
  const result = await createProjectGateBootstrap({ runtime, role: payload.agent_type ?? payload.agentType, workspace: payload.cwd });
  const additionalContext = result.context ?? "";
  process.stdout.write(`${JSON.stringify({ hookSpecificOutput: { hookEventName: "SubagentStart", additionalContext } })}\n`);
  if (result.diagnostic) process.stderr.write(`project-gate-bootstrap: ${result.diagnostic}\n`);
}

if (process.argv[1] && resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  main().catch((error) => { process.stderr.write(`project-gate-bootstrap: ${error.message}\n`); process.exitCode = 1; });
}
