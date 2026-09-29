/**
 * OMP runtime boundary guard for project agents.
 *
 * Canonical role instructions remain the behavioral source of truth. This
 * extension is defense-in-depth: it blocks tool capabilities that a protected
 * role should never need at runtime.
 */

export const CANONICAL_READ_ONLY_ROLES = new Set([
  "thinker",
  "uiux_designer",
]);

// req_analyzer and explorer intentionally run with workspace-write capability.
// Their canonical role contracts still reserve production/test implementation
// ownership for implementer/tester; this guard no longer blocks their generic
// workspace, shell, or CodeGraph/index maintenance operations.

// This role may own review-report artifacts canonically, but OMP uses the
// stricter runtime profile: return the review in the task handoff instead of
// mutating the workspace. Planner remains a scoped writer because planning
// document persistence is an intentional capability.
export const RETURN_ONLY_ROLES = new Set(["code_reviewer"]);

const FILE_MUTATION_TOOLS = new Set([
  "write",
  "edit",
  "ast_edit",
  "apply_patch",
  "notebook_edit",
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

export function evaluateToolCall(role, toolName, input) {
  const normalizedRole = String(role ?? "").trim().toLowerCase();
  const normalizedTool = String(toolName ?? "").trim().toLowerCase();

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
    const role = normalizeRole(ctx);
    const reason = evaluateToolCall(role, event?.toolName, event?.input);
    if (reason) return { block: true, reason };
    return undefined;
  });
}
