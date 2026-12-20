/**
 * OMP runtime boundary guard for project agents.
 *
 * Canonical role instructions remain the behavioral source of truth. This
 * extension is defense-in-depth: it blocks tool capabilities that a protected
 * role should never need at runtime.
 */

import { bridgeDenied, delegatedWorkspace, mapTargets } from "../../.agents/scripts/knowledge-core-task-guard.mjs";

export const CANONICAL_READ_ONLY_ROLES = new Set([
  "thinker",
  "uiux_designer",
]);

// Analysis and index maintenance are not production or test write authority.

// This role may own review-report artifacts canonically, but OMP uses the
// stricter runtime profile: return the review in the task handoff instead of
// mutating the workspace. Planner remains a scoped writer because planning
// document persistence is an intentional capability.
export const RETURN_ONLY_ROLES = new Set(["code_reviewer"]);

const BOUNDED_WRITE_ROLES = new Set(["worker"]);

const FILE_MUTATION_TOOLS = new Set([
  "write",
  "edit",
  "ast_edit",
  "apply_patch",
  "notebook_edit",
]);

const MCP_READ_VERBS = new Set([
  "callers",
  "callees",
  "check",
  "compare",
  "explore",
  "fetch",
  "files",
  "find",
  "get",
  "impact",
  "inspect",
  "list",
  "lookup",
  "node",
  "query",
  "read",
  "retrieve",
  "search",
  "status",
  "view",
]);

const MCP_MUTATION_VERBS = new Set([
  "accept",
  "add",
  "apply",
  "approve",
  "archive",
  "assign",
  "cancel",
  "close",
  "commit",
  "create",
  "decline",
  "delete",
  "draft",
  "edit",
  "grant",
  "label",
  "mark",
  "merge",
  "move",
  "patch",
  "post",
  "publish",
  "push",
  "remove",
  "rename",
  "reopen",
  "reply",
  "request",
  "resolve",
  "respond",
  "restore",
  "revoke",
  "send",
  "set",
  "share",
  "star",
  "submit",
  "sync",
  "trash",
  "unresolve",
  "unstar",
  "update",
  "upload",
  "write",
]);

const SAFE_GIT_SUBCOMMANDS = new Set([
  "diff",
  "grep",
  "log",
  "ls-files",
  "merge-base",
  "name-rev",
  "rev-parse",
  "show",
  "status",
]);

function normalizeRole(ctx) {
  return String(ctx?.agent?.name ?? "").trim().toLowerCase();
}

function extractXdDevice(input) {
  const path = String(input?.path ?? "").trim().toLowerCase();
  if (!path.startsWith("xd://")) return null;
  return path.slice("xd://".length);
}

export function classifyMcpToolName(toolName) {
  const normalized = String(toolName ?? "").trim().toLowerCase();
  if (!normalized.startsWith("mcp__")) return "not_mcp";

  const words = normalized
    .slice("mcp__".length)
    .split(/[_-]+/)
    .filter(Boolean);

  if (!words.length) return "unknown";

  // Mutation wins even when a compound tool name also contains a read verb
  // (for example: get_and_update).
  if (words.some(word => MCP_MUTATION_VERBS.has(word))) return "mutating";
  if (words.some(word => MCP_READ_VERBS.has(word))) return "read_only";
  return "unknown";
}

function classifyXdMcpCall(toolName, input) {
  if (String(toolName ?? "").trim().toLowerCase() !== "write") return null;

  const device = extractXdDevice(input);
  if (!device || !device.startsWith("mcp__")) return null;

  return {
    device,
    classification: classifyMcpToolName(device),
  };
}

function shellWords(command) {
  return String(command)
    .trim()
    .split(/\s+/)
    .filter(Boolean);
}

export function isSafeInspectionBash(command) {
  const raw = String(command ?? "").trim();
  if (!raw) return false;

  // Fail closed for composition, redirection, substitution, and multiline
  // commands. Protected roles have read/grep/glob tools for composition.
  if (/[\n\r;&|<>]/.test(raw) || /\$\(|`/.test(raw)) return false;

  if (raw === "pwd") return true;

  const words = shellWords(raw);
  if (words[0] !== "git") return false;

  // Permit common global git options before the subcommand, without trying to
  // implement a full git parser. Options that require a following value are
  // handled explicitly.
  let index = 1;
  while (index < words.length && words[index].startsWith("-")) {
    const option = words[index];
    if (option === "-C" || option === "--git-dir" || option === "--work-tree") {
      index += 2;
    } else if (
      option.startsWith("--git-dir=") ||
      option.startsWith("--work-tree=") ||
      option === "--no-pager" ||
      option === "--paginate" ||
      option === "-P"
    ) {
      index += 1;
    } else {
      return false;
    }
  }

  const subcommand = words[index];
  return SAFE_GIT_SUBCOMMANDS.has(subcommand);
}

export function isAllowedWorkerBash(command, workspace) {
  let raw = String(command ?? "").trim();
  // The live gate verifies the physical cwd. Inspect the remaining command
  // independently; a cwd prefix cannot widen the compile/inspection allowlist.
  if(workspace) {
    const prefix=`cd "${workspace}" &&`;
    if(!raw.startsWith(prefix) || /[$"`\r\n]/.test(workspace)) return false;
    raw=raw.slice(prefix.length).trim();
  }
  if (!raw || /[\n\r;&|<>`]/.test(raw) || /\$\(/.test(raw)) return false;
  if (/(?:--output(?:=|\s)|--ext-diff|--pre(?:=|\s)|--pre-glob|--exec-path)/.test(raw)) return false;
  if (isSafeInspectionBash(raw)) return true;
  const words = shellWords(raw);
  if (["rg", "grep", "cat", "head", "tail", "ls", "wc", "pwd"].includes(words[0])) {
    return !words.some((arg, index) => index > 0 && arg.startsWith("-") && !["-n", "-l", "--files", "--fixed-strings", "-F"].includes(arg));
  }
  // Bounded build commands can run project hooks; filesystem isolation is
  // still a separate concern and the parent must review the actual delta.
  if (["mvn", "./mvnw"].includes(words[0])) {
    return words.includes("compile") && words.slice(1).every(arg => ["-q", "-DskipTests", "-DskipTests=true", "compile"].includes(arg));
  }
  if (words[0] === "node") return words.length === 3 && words[1] === "--check" && !words[2].startsWith("-");
  return false;
}

function staticTarget(role, name, routed) {
  // Candidate directories can live below the target Git metadata. Classify
  // the already verified worktree-relative suffix, never that prefix.
  const raw = name.replaceAll("\\", "/").toLowerCase();
  const ref = routed ? raw.replace(/^.*\/knowledge-snapshots\/[a-f0-9]{64}\//,"") : raw;
  const deny = () => { throw Error("Wrong path kind for this role; request approval or assign the correct scope"); };
  if (/(^|\/)\.\.?(\/|$)|(^|\/)\.git(\/|$)/.test(ref)) deny();
  if (/(^|\/)\.agents\/orchestration\/runtime(\/|$)/.test(ref)) {
    // Only a preceding, live attempt check may route an allocated report.
    if (!routed) deny();
    return name;
  }
  const test = /(^|\/)(tests?|__tests__|specs?)(\/|$)|(^|\/)test_[^/]+$|\.(test|spec)\.[^/]+$/.test(ref);
  const plan = /(^|\/)\.agents\/plans\/|(^|\/)(plan|implementation-plan|verification|verification-plan|tasks|spec)\.md$/.test(ref);
  if (role === "tester" && !test && !routed) deny();
  if (role === "planner" && !/(^|\/)\.agents\/plans\//.test(ref)) deny();
  if (!routed && ["implementer", "worker"].includes(role) && (test || plan)) deny();
  if (role === "worker" && !routed && /(^|\/)src\/main\//.test(ref)) deny();
  if (["req_analyzer","explorer"].includes(role) && !/(^|\/)\.(analysis|codegraph)\//.test(ref)) deny();
  if (!["implementer","tester","planner","worker","req_analyzer","explorer"].includes(role)) deny();
  return name;
}

export function evaluateToolCall(role, toolName, input, routed = false, workspace) {
  const normalizedRole = String(role ?? "").trim().toLowerCase();
  const normalizedTool = String(toolName ?? "").trim().toLowerCase();
  // Bridge checks classify execution only. Source contents confer no access
  // and never replace the independent role/path checks below.
  if (bridgeDenied(normalizedTool, input)) return "Use the main host operation; child bridge access is forbidden";
  if (FILE_MUTATION_TOOLS.has(normalizedTool) && !/^(agent|proc|xd):\/\//.test(input?.path)) {
    if (!["edit","write"].includes(normalizedTool)) return "Use guarded edit/write for approved scope";
    try { mapTargets(input, name => staticTarget(normalizedRole,name,routed)); }
    catch (error) { return error.message; }
  }

  const protectedRole =
    CANONICAL_READ_ONLY_ROLES.has(normalizedRole) ||
    RETURN_ONLY_ROLES.has(normalizedRole);

  // Worker may write approved workspace files, but cannot mutate external MCP
  // services or Git history through the project guard. Shell checks are
  // defense-in-depth; approval, sandbox and postflight remain authoritative.
  if (BOUNDED_WRITE_ROLES.has(normalizedRole)) {
    const xdDevice = extractXdDevice(input);
    if (normalizedTool === "write" && xdDevice && !xdDevice.startsWith("mcp__")) {
      return "worker may not call unknown xd:// devices";
    }
    const mcpDevice = classifyXdMcpCall(normalizedTool, input);
    if (mcpDevice) return mcpDevice.classification === "read_only" ? null : "worker may not mutate or use unclassified MCP devices";
    const mcpClass = classifyMcpToolName(normalizedTool);
    if (mcpClass !== "not_mcp") return mcpClass === "read_only" ? null : "worker may not mutate or use unclassified MCP tools";
    if (normalizedTool === "bash" && !isAllowedWorkerBash(input?.command,workspace)) {
      return "worker bash restricted to inspection or narrow compile/static commands";
    }
    return null;
  }

  if (!protectedRole) return null;

  // OMP mounts discoverable MCP tools behind the built-in write transport:
  // write(path="xd://mcp__...", content=...). This is device dispatch, not a
  // filesystem write. Allow only MCP tools whose registered names can be
  // conservatively classified as read-only; fail closed for mutation/unknown.
  const xdMcp = classifyXdMcpCall(normalizedTool, input);
  if (xdMcp) {
    if (xdMcp.classification === "read_only") return null;
    if (xdMcp.classification === "mutating") {
      return `${normalizedRole} may not call mutating MCP device '${xdMcp.device}'`;
    }
    return `${normalizedRole} may not call unclassified MCP device '${xdMcp.device}'`;
  }

  // Directly exposed MCP tools use the same read/mutation classification.
  const directMcpClass = classifyMcpToolName(normalizedTool);
  if (directMcpClass === "mutating") {
    return `${normalizedRole} may not call mutating MCP tool '${normalizedTool}'`;
  }
  if (directMcpClass === "unknown") {
    return `${normalizedRole} may not call unclassified MCP tool '${normalizedTool}'`;
  }
  if (directMcpClass === "read_only") return null;

  if (CANONICAL_READ_ONLY_ROLES.has(normalizedRole)) {
    if (normalizedTool === "bash" || FILE_MUTATION_TOOLS.has(normalizedTool)) {
      return `${normalizedRole} is runtime read-only; ${normalizedTool} is blocked by project policy`;
    }
    return null;
  }

  if (RETURN_ONLY_ROLES.has(normalizedRole)) {
    if (FILE_MUTATION_TOOLS.has(normalizedTool)) {
      return `${normalizedRole} uses a return-only runtime profile; persist the review through the orchestrator instead of writing workspace files`;
    }
    if (normalizedTool === "bash") {
      const command = String(input?.command ?? "");
      if (!isSafeInspectionBash(command)) {
        return `${normalizedRole} bash is restricted to read-only Git inspection commands and pwd`;
      }
    }
  }

  return null;
}

export default function enforceAgentBoundaries(pi) {
  pi.on("tool_call", async (event, ctx) => {
    if (ctx.agent?.kind === "main") return undefined;
    const role = normalizeRole(ctx);
    // The core extension runs first and revises every admitted filesystem
    // target. Static classification never supplies missing attempt evidence.
    const routed = ctx.agent?.kind === "sub" && (["implementer","tester","planner","worker"].includes(role) ||
      role==="explorer" && ctx.agent.depth===2);
    const workspace=role==="worker" && ctx.cwd ? delegatedWorkspace(ctx.cwd,ctx.agent.id) : undefined;
    const reason = evaluateToolCall(role, event?.toolName, event?.input, routed, workspace);
    if (reason) return { block: true, reason };
    return undefined;
  });
}
