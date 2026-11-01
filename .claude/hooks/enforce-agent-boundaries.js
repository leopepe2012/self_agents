#!/usr/bin/env node
/*
 * PreToolUse guard for canonical read-only Claude subagents.
 *
 * Defense-in-depth only: canonical role instructions remain authoritative.
 * This hook prevents the read-only roles from directly mutating workspace or
 * external systems through built-in write tools, shell commands, or MCP actions.
 */

const BOUNDED_WRITE_AGENTS = new Set(["worker"]);

const READ_ONLY_AGENTS = new Set([
  "thinker",
  "uiux_designer",
]);

const DIRECT_WRITE_TOOLS = new Set(["Edit", "Write", "NotebookEdit"]);
const SHELL_TOOLS = new Set(["Bash", "Shell", "PowerShell"]);

const MCP_READ_VERBS = new Set([
  "get", "fetch", "search", "list", "read", "find", "query", "lookup",
  "retrieve", "inspect", "view", "check", "compare",
]);

const MCP_MUTATION_VERBS = new Set([
  "add", "apply", "approve", "archive", "assign", "cancel", "close",
  "accept", "commit", "create", "decline", "delete", "draft", "edit", "grant",
  "label", "mark", "merge", "move", "patch", "post", "publish", "push", "remove",
  "rename", "reopen", "reply", "request", "resolve", "respond", "restore", "revoke",
  "send", "set", "share", "star", "submit", "trash", "unresolve", "unstar",
  "update", "upload", "write",
]);

const SAFE_SIMPLE_COMMANDS = new Set([
  "cat", "grep", "head", "ls", "pwd", "rg", "stat", "tail", "wc",
]);

const SAFE_GIT_SUBCOMMANDS = new Set([
  "diff", "grep", "log", "ls-files", "merge-base", "name-rev", "rev-parse",
  "show", "status",
]);

function deny(reason) {
  process.stdout.write(JSON.stringify({
    hookSpecificOutput: {
      hookEventName: "PreToolUse",
      permissionDecision: "deny",
      permissionDecisionReason: reason,
    },
  }));
}

function hasUnsafeShellSyntax(command) {
  // Reject shell composition/redirection/substitution. A read-only agent can
  // issue multiple separate tool calls instead of composing commands.
  return /(?:\r|\n|&&|\|\||[;|<>`]|\$\()/.test(command);
}

function isSafeGitCommand(tokens) {
  if (tokens.length < 2 || tokens[0] !== "git") return false;

  let index = 1;
  while (tokens[index] === "--no-pager") index += 1;
  if (tokens[index] === "-C") {
    if (!tokens[index + 1]) return false;
    index += 2;
  }

  const sub = tokens[index];
  if (!SAFE_GIT_SUBCOMMANDS.has(sub)) return false;

  // Read-only subcommands are safe for ordinary flags. Explicitly reject
  // options known to invoke external commands or write output files.
  const joined = tokens.slice(index + 1).join(" ");
  if (/--output(?:=|\s)|--exec-path|--config-env|--no-optional-locks=false/.test(joined)) {
    return false;
  }
  return true;
}

function isSafeShellCommand(command) {
  if (typeof command !== "string") return false;
  const trimmed = command.trim();
  if (!trimmed || hasUnsafeShellSyntax(trimmed)) return false;

  // Deliberately reject shell wrappers and interpreters: once arbitrary code is
  // admitted, a lexical read-only check is no longer meaningful.
  const tokens = trimmed.match(/(?:[^\s"']+|"[^"]*"|'[^']*')+/g) || [];
  if (!tokens.length) return false;

  const executable = tokens[0].replace(/^.*[\\/]/, "");
  if (executable === "git") return isSafeGitCommand(tokens);
  return SAFE_SIMPLE_COMMANDS.has(executable);
}

function classifyMcpTool(toolName) {
  if (!toolName.startsWith("mcp__")) return "not_mcp";
  const parts = toolName.split("__");
  const action = (parts[parts.length - 1] || "").toLowerCase();
  if (!action) return "unknown";

  const words = action.split(/[_-]+/).filter(Boolean);
  if (!words.length) return "unknown";
  if (MCP_MUTATION_VERBS.has(words[0])) return "mutating";
  if (MCP_READ_VERBS.has(words[0])) {
    for (let i = 1; i < words.length; i += 1) {
      if ((words[i - 1] === "and" || words[i - 1] === "or") && MCP_MUTATION_VERBS.has(words[i])) {
        return "mutating";
      }
    }
    return "read_only";
  }
  return "unknown";
}

function extractCommand(toolInput) {
  if (!toolInput || typeof toolInput !== "object") return null;
  return toolInput.command ?? toolInput.cmd ?? toolInput.script ?? null;
}

function isAllowedWorkerShellCommand(command) {
  if (typeof command !== "string" || !command.trim()) return false;
  const raw = command.trim();
  if (/(?:--output(?:=|\\s)|--ext-diff|--pre(?:=|\\s)|--pre-glob|--exec-path)/.test(raw)) return false;
  if (isSafeShellCommand(raw)) return true;
  if (hasUnsafeShellSyntax(raw)) return false;
  const words = raw.match(/(?:[^\\s"']+|"[^"]*"|'[^']*')+/g) || [];
  if (["mvn", "./mvnw"].includes(words[0])) {
    return words.includes("compile") && words.slice(1).every(arg => ["-q", "-DskipTests", "-DskipTests=true", "compile"].includes(arg));
  }
  if (words[0] === "node") return words.length === 3 && words[1] === "--check" && !words[2].startsWith("-");
  return false;
}

function evaluate(input) {
  const caller = input.agent_type || input.agentType;
  if (!caller || (!READ_ONLY_AGENTS.has(caller) && !BOUNDED_WRITE_AGENTS.has(caller))) return null;

  const tool = input.tool_name || input.toolName || "";
  const toolInput = input.tool_input || input.toolInput || {};

  if (BOUNDED_WRITE_AGENTS.has(caller)) {
    // Worker keeps filesystem Edit/Write permission, not external mutation authority.
    const mcpClass = classifyMcpTool(tool);
    if (mcpClass === "mutating" || mcpClass === "unknown") return `Blocked: worker may not call mutating/unknown MCP action '${tool}'.`;
    if (SHELL_TOOLS.has(tool) && !isAllowedWorkerShellCommand(extractCommand(toolInput))) {
      return "Blocked: worker shell restricted to inspection or narrow compile/static commands.";
    }
    return null;
  }

  if (DIRECT_WRITE_TOOLS.has(tool)) {
    return `Blocked: '${caller}' is a read-only agent and may not use ${tool}.`;
  }

  if (SHELL_TOOLS.has(tool)) {
    const command = extractCommand(toolInput);
    if (!isSafeShellCommand(command)) {
      return `Blocked: '${caller}' may execute only a conservative allowlist of read-only shell commands. Run the read operation as separate safe commands or return the required evidence to the orchestrator.`;
    }
    return null;
  }

  const mcpClass = classifyMcpTool(tool);
  if (mcpClass === "mutating") {
    return `Blocked: '${caller}' is read-only and may not call mutating MCP action '${tool}'.`;
  }
  if (mcpClass === "unknown") {
    return `Blocked: MCP action '${tool}' is not classified as read-only for '${caller}'. Use a known read-only action or return the access gap to the orchestrator.`;
  }

  return null;
}

if (require.main === module) {
  let raw = "";
  process.stdin.on("data", chunk => (raw += chunk));
  process.stdin.on("end", () => {
    let input;
    try {
      input = JSON.parse(raw || "{}");
    } catch {
      process.exit(0);
    }

    const reason = evaluate(input);
    if (reason) deny(reason);
    process.exit(0);
  });
}

module.exports = { classifyMcpTool, evaluate, isSafeShellCommand, isAllowedWorkerShellCommand };
