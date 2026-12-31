/**
 * OMP nested delegation (initial OMP wave).
 *
 * Native task recursion remains the first depth gate. This extension adds a
 * project-owned allowlist, bounded per-parent admission, context validation,
 * and tool/path guards for nested explorer sessions. Runtime certification is
 * intentionally deferred; see the contract and README before enabling.
 */
import fs from "node:fs";
import path from "node:path";
import { spawnSync } from "node:child_process";
import { fileURLToPath } from "node:url";
import { coreNestedReason, supportParent, reserveCoreWriter, releaseCoreWriter, attachedCoreRoot, delegatedRoot, delegatedWorkspace, localSuite, mapTargets } from "../../.agents/scripts/knowledge-core-task-guard.mjs";
import { classifyMcpToolName, isSafeInspectionBash, isAllowedWorkerBash } from "./enforce-agent-boundaries.mjs";

export const NESTED_POLICY = Object.freeze({
  maxActiveChildrenPerParent: 2,
  roleAllowlist: Object.freeze({
    planner: Object.freeze(["explorer"]),
    code_reviewer: Object.freeze(["explorer"]),
    implementer: Object.freeze(["explorer", "worker"]),
  }),
});
export const ENVELOPE_BEGIN = "NESTED_DELEGATION_ENVELOPE_BEGIN";
export const ENVELOPE_END = "NESTED_DELEGATION_ENVELOPE_END";
const ID = /^[A-Za-z0-9_-]{1,80}$/;
const SUPPORT_ROOT = ".agents/orchestration/runtime/nested-support";
const READ_TOOLS = new Set(["read", "grep", "glob", "lsp", "web_search", "yield"]);
const TERMINAL = new Set(["completed", "failed", "aborted", "cancelled", "vetoed"]);
const LIFECYCLE = "task:subagent:lifecycle";
const processScript = fileURLToPath(new URL("../../.agents/scripts/knowledge_process.py", import.meta.url));

/** Native OMP AgentOutputManager prefixes depth-2 ids with parentId + ".". */
export function nestedChildId(parentId, requestedName) {
  if (!nonempty(parentId) || !ID.test(requestedName ?? "")) return null;
  return parentId + "." + requestedName;
}

function deny(reason) {
  return { block: true, reason: "nested-delegation: " + reason };
}
function nonempty(v) {
  return typeof v === "string" && v.trim().length > 0;
}
function sameRoot(declared, actual) {
  return nonempty(declared) && path.resolve(actual, declared) === path.resolve(actual);
}
function safeRelative(p) {
  if (!nonempty(p) || path.isAbsolute(p) || p.includes("\\") || p.split("/").some(x => !x || x === "." || x === "..")) return false;
  return path.posix.normalize(p) === p;
}
function existingRegularReference(root, name) {
  if (!safeRelative(name)) return false;
  try {
    const full = path.resolve(root, name);
    if (!full.startsWith(path.resolve(root) + path.sep)) return false;
    const stat = fs.lstatSync(full);
    if (!stat.isFile() || stat.isSymbolicLink() || stat.size === 0) return false;
    const real = fs.realpathSync(full);
    return real.startsWith(fs.realpathSync(root) + path.sep);
  } catch {
    return false;
  }
}
export function parseNestedEnvelope(text) {
  if (typeof text !== "string") return null;
  const a = text.indexOf(ENVELOPE_BEGIN);
  if (a < 0 || text.indexOf(ENVELOPE_BEGIN, a + ENVELOPE_BEGIN.length) !== -1) return null;
  const b = text.indexOf(ENVELOPE_END, a + ENVELOPE_BEGIN.length);
  if (b < 0 || text.indexOf(ENVELOPE_END, b + ENVELOPE_END.length) !== -1) return null;
  try {
    const parsed = JSON.parse(text.slice(a + ENVELOPE_BEGIN.length, b).trim());
    return parsed && typeof parsed === "object" && !Array.isArray(parsed) ? parsed : null;
  } catch {
    return null;
  }
}
function requiredSections(prompt) {
  return ["Assignment", "References", "Scope and constraints", "Completion and verification", "Handoff"].every(s => prompt.includes(s));
}
/**
 * OMP task.batch is enabled by default. Every nested dispatch, even for
 * one child, must provide a nonempty shared context and tasks[].
 */
export function validateNestedTaskBatch(raw) {
  if (!raw || typeof raw !== "object" || Array.isArray(raw) ||
      !Array.isArray(raw.tasks) || raw.tasks.length === 0) {
    return "missing tasks: call task with { context: string, tasks: [item] }, even for one child";
  }
  if (!nonempty(raw.context)) return "missing shared context: task.batch requires a nonempty context alongside tasks[]";
  if (["agent","task","taskFile","name","solutionSpace","tools"].some(key => Object.hasOwn(raw,key))) {
    return "invalid batch shape: move name, agent, solutionSpace and task into tasks[]; context stays at top level";
  }
  return null;
}

export function validateNestedTask(item, agent, root) {
  if (!item || typeof item !== "object" || !ID.test(item.name ?? "")) return "named nested task required";
  if (!nonempty(item.solutionSpace)) return "nested task requires a nonempty solutionSpace";
  if (!NESTED_POLICY.roleAllowlist[agent?.name]?.includes(item.agent)) return "nested parent/child role pair denied";
  if (!nonempty(item.task) || !requiredSections(item.task)) return "five-section prompt required";
  const e = parseNestedEnvelope(item.task);
  if (!e || e.protocol !== "nested-delegation/v1") return "structured nested envelope missing";
  if (e.delegation_id !== item.name || e.parent?.id !== agent?.id || e.parent?.role !== agent?.name || e.child?.role !== item.agent || !nestedChildId(agent?.id, item.name)) return "delegation/parent/child identity mismatch";
  if (!sameRoot(e.context?.repository_root, root)) return "repository root mismatch";
  if (!nonempty(e.source?.reference) || !["request", "review", "workflow"].includes(e.source?.kind)) return "source reference required";
  if (!Array.isArray(e.context?.requirements) || !e.context.requirements.length || e.context.requirements.some(x => !nonempty(x))) return "source-linked requirements required";
  if (e.handoff?.context_preflight !== true || e.handoff?.evidence_refs !== true) return "child preflight/evidence handoff required";
  const refs = e.context?.artifact_refs ?? [];
  if (!Array.isArray(refs) || refs.some(p => !existingRegularReference(root, p))) return "missing, unsafe, or stale explicit artifact reference";
  // OMP task.tools is NOT a builtin-tool allowlist. It references tools
  // registered in the parent's Python/JS eval kernel and causes the native
  // "Unknown eval tool(s)" failure for read/grep/glob/bash/yield.
  // Builtin tool exposure comes from .omp/agents/<role>.md instead; every
  // nested child tool call is checked against its mutation boundary below.
  if (Object.hasOwn(item, "tools")) return "omit task.tools: it selects parent eval-kernel tools, not built-in subagent permissions";
  const boundary = e.mutation_boundary;
  if (item.agent === "worker") {
    if (boundary?.write_intent === "none") {
      if (boundary.ownership !== "read_only" || boundary.baseline_required !== false ||
          !Array.isArray(boundary.allowed_paths) || boundary.allowed_paths.length !== 0) return "read-only worker boundary required";
    } else if (boundary?.write_intent === "production") {
      if (agent.name !== "implementer" || boundary.ownership !== "approved_production" ||
          boundary.baseline_required !== true || !existingRegularReference(root, boundary.approved_scope_ref) ||
          !existingRegularReference(root, boundary.workspace_baseline_ref) ||
          !existingRegularReference(root, e.worker_dispatch_ref) ||
          !existingRegularReference(root, e.runtime_state_ref)) return "approved worker requires existing workflow dispatch, approval and baseline refs";
      if (!validateWorkerAuthorization(root, e)) return "worker production dispatch is not valid against runtime approval and scope";
    } else return "unsupported worker mutation boundary";
    return null;
  }
  if (boundary?.ownership !== "workspace_write" || !["none", "support_artifacts"].includes(boundary?.write_intent)) return "unsupported mutation boundary";
  if (boundary.write_intent === "none" && (boundary.baseline_required !== false || (boundary.allowed_paths ?? []).length !== 0)) return "no-write dispatch must not declare writable paths/baseline";
  if (boundary.write_intent === "support_artifacts") {
    if (boundary.baseline_required !== true || !Array.isArray(boundary.allowed_paths) || boundary.allowed_paths.length !== 1 || boundary.allowed_paths[0] !== SUPPORT_ROOT + "/" + item.name || !existingRegularReference(root, boundary.workspace_baseline_ref)) return "support write requires isolated scope and an existing baseline evidence file";
  }
  return null;
}
/**
 * Walk every path component without following workspace-local symlinks.
 * Creating support directories must use the same walk as write authorization:
 * a lexical prefix or only checking destination realpath is insufficient.
 */
function checkWorkspaceComponents(root, relative, { createDirectories = false, fileLeaf = false } = {}) {
  if (!safeRelative(relative)) return false;
  try {
    const canonicalRoot = fs.realpathSync(root);
    const rootPath = path.resolve(root);
    let current = rootPath;
    const components = relative.split("/");
    for (let i = 0; i < components.length; i++) {
      current = path.join(current, components[i]);
      const isLeaf = i === components.length - 1;
      let stat;
      try {
        stat = fs.lstatSync(current);
      } catch (error) {
        if (error?.code !== "ENOENT") return false;
        if (createDirectories) {
          // mkdir without recursive: true, after checking each existing ancestor.
          fs.mkdirSync(current);
          stat = fs.lstatSync(current);
        } else if (fileLeaf && isLeaf) {
          // New file directly inside a pre-verified parent directory.
          return true;
        } else {
          return false;
        }
      }
      if (stat.isSymbolicLink()) return false;
      if (fileLeaf && isLeaf) {
        if (!stat.isFile() || stat.nlink !== 1) return false;
      } else if (!stat.isDirectory()) return false;
      const real = fs.realpathSync(current);
      if (!real.startsWith(canonicalRoot + path.sep)) return false;
    }
    return true;
  } catch {
    return false;
  }
}

export function prepareSupportDirectory(root, allowed) {
  if (!safeRelative(allowed) || !allowed.startsWith(SUPPORT_ROOT + "/")) return false;
  return checkWorkspaceComponents(root, allowed, { createDirectories: true });
}

function startSupport(ctx, slot, childId) {
  const { delegation_id, source, mutation_boundary } = slot.envelope;
  const allowed = mutation_boundary.allowed_paths[0];
  const root = fs.realpathSync(ctx.cwd);
  const parent = supportParent(root, ctx.agent, ctx.sessionManager?.getSessionFile?.());
  if (!parent.workflow_id && source.kind === "workflow") throw Error("no authenticated workflow parent");
  const response = spawnSync("python", ["-B", processScript, "--host-identity", String(process.pid)],
    { cwd: root, encoding: "utf8", timeout: 10000, killSignal: "SIGKILL", maxBuffer: 1024 * 1024, windowsHide: true });
  if (response.error || response.status !== 0) throw Error("cannot identify support host");
  const host = JSON.parse(response.stdout);
  if (host.pid !== process.pid || !host.start_utc_ticks || !host.domain) throw Error("invalid support host");
  const record = { delegation_id, ...parent, parent_kind: parent.workflow_id ? "workflow" : source.kind,
    parent_id: ctx.agent.id, child_id: childId, host, status: "active",
    started_at: new Date().toISOString(), finished_at: null };
  if (!checkWorkspaceComponents(root, SUPPORT_ROOT, { createDirectories: true }))
    throw Error("unsafe support root");
  const ref = allowed + ".delegation.json";
  const file = path.join(root, ref);
  const bytes = JSON.stringify(record) + "\n";
  // Allocate the host-owned sibling first. A crash must never leave an
  // unrecorded writable subtree, or adopt an orphan from another dispatch.
  if (fs.existsSync(path.join(root, allowed))) throw Error("existing support allocation");
  fs.writeFileSync(file, bytes, { flag: "wx", flush: true });
  slot.support = { root, allowed, file, ref, bytes, record };
  fs.mkdirSync(path.join(root, allowed));
  slot.support.created = true;
}

function finishSupport(entry) {
  if (!entry.support) return;
  const { root, allowed, file, ref, bytes, record, created } = entry.support;
  if (!checkWorkspaceComponents(root, ref, { fileLeaf: true }) ||
      fs.readFileSync(file, "utf8") !== bytes) throw Error("nested support record changed");
  const finished = { ...record, status: "finished", finished_at: new Date().toISOString() };
  const temp = file + ".tmp";
  fs.writeFileSync(temp, JSON.stringify(finished) + "\n", { flag: "wx", flush: true });
  fs.renameSync(temp, file);
  entry.support = null;
  if (created && checkWorkspaceComponents(root, allowed, {})) {
    const dir = path.join(root, allowed);
    if (!fs.readdirSync(dir).length) fs.rmdirSync(dir);
  }
}

// A child has its own extension instance, not its parent's session ledger.
// Bind it to the original host record and recheck those bytes on every write.
function supportAllocation(ctx, envelope) {
  const id = envelope.delegation_id;
  const allowed = SUPPORT_ROOT + "/" + id;
  const paths = envelope.mutation_boundary.allowed_paths;
  if (!ID.test(id) || !Array.isArray(paths) || paths.length !== 1 || paths[0] !== allowed) return;
  const ref = allowed + ".delegation.json";
  try {
    const root = fs.realpathSync(ctx.cwd);
    if (!checkWorkspaceComponents(root, ref, { fileLeaf: true })) return;
    const file = path.join(root, ref);
    const bytes = fs.readFileSync(file, "utf8");
    const record = JSON.parse(bytes);
    if (record.status === "active" && record.finished_at === null && record.host?.pid === process.pid &&
        record.delegation_id === id && record.parent_id === ctx.agent.parentId && record.child_id === ctx.agent.id)
      return { file, bytes };
  } catch { return; }
}

function isOwnedSupportPath(root, allowed, requested) {
  if (!nonempty(requested) || requested.startsWith("xd://") || !safeRelative(allowed)) return false;
  const relative = path.relative(path.resolve(root), path.resolve(root, requested)).split(path.sep).join("/");
  if (!safeRelative(relative) || !relative.startsWith(allowed + "/")) return false;
  if (!allowed.startsWith(SUPPORT_ROOT + "/") || !ID.test(allowed.slice(SUPPORT_ROOT.length + 1))) return false;
  // Missing intermediate directories are rejected; only the dedicated support
  // directory is prepared, not arbitrary unverified subtrees.
  return checkWorkspaceComponents(root, relative, { fileLeaf: true });
}
/**
 * Validate worker production against the already-authoritative orchestrator
 * dispatch validator. A model-written envelope is never an approval.
 * No artificial approval records or derived fallback scope are accepted.
 */
export function validateWorkerAuthorization(root, envelope) {
  const dispatchFile = envelope?.worker_dispatch_ref;
  const stateFile = envelope?.runtime_state_ref;
  if (!existingRegularReference(root, dispatchFile) || !existingRegularReference(root, stateFile)) return false;
  // The runtime is stored only in the canonical project-owned workflow folder.
  if (!/^\.agents\/orchestration\/runtime\/[A-Za-z0-9_-]+\.json$/.test(stateFile)) return false;
  try {
    const runtime = JSON.parse(fs.readFileSync(path.join(root, stateFile), "utf8"));
    const dispatch = JSON.parse(fs.readFileSync(path.join(root, dispatchFile), "utf8"));
    const b = envelope.mutation_boundary;
    const scope = dispatch.worker_scope;
    const approved = runtime?.approval;
    if (dispatch.agent !== "worker" || dispatch.delegated_owner !== "implementer" ||
        dispatch.execution_mode !== "delegated_production" ||
        dispatch.workflow_id !== runtime.workflow_id ||
        !["IMPLEMENTATION", "REMEDIATION"].includes(dispatch.current_state) ||
        dispatch.current_state !== runtime.current_state ||
        runtime.active_agent !== "implementer" || runtime.status !== "running" ||
        !["approved", "granted"].includes(approved?.status) ||
        dispatch.mutation_boundary?.write_intent !== "production" ||
        dispatch.mutation_boundary?.ownership !== "approved_production" ||
        dispatch.mutation_boundary?.approved_scope_ref !== b.approved_scope_ref ||
        dispatch.mutation_boundary?.workspace_baseline_ref !== b.workspace_baseline_ref ||
        !Array.isArray(scope?.allowed_paths) || !scope.allowed_paths.length ||
        !Array.isArray(b.allowed_paths) || JSON.stringify(scope.allowed_paths) !== JSON.stringify(b.allowed_paths) ||
        scope.operation !== b.operation || scope.expected_change !== b.expected_change ||
        !Array.isArray(dispatch.assignments?.task_ids) || !dispatch.assignments.task_ids.length) return false;
    const python = process.platform === "win32" ? [["python"], ["py", "-3"]] : [["python3"], ["python"]];
    const script = path.join(root, ".agents/scripts/validate_subagent_dispatch.py");
    for (const candidate of python) {
      const outcome = spawnSync(candidate[0], [...candidate.slice(1), script, "--root", root,
        "--runtime", path.join(root, stateFile), "--dispatch", path.join(root, dispatchFile)],
        { cwd: root, encoding: "utf8", timeout: 10000, killSignal: "SIGKILL", maxBuffer: 1024 * 1024, windowsHide: true });
      if (outcome.error?.code === "ENOENT") continue;
      return !outcome.error && outcome.status === 0 && JSON.parse(outcome.stdout ?? "{}").valid === true;
    }
  } catch { return false; }
  return false;
}

export function evaluateNestedWorkerTool(toolName, input, boundary, root, evidence, workspace) {
  const name = String(toolName ?? "").toLowerCase();
  if (READ_TOOLS.has(name) || readOnlyMcp(name, input)) return null;
  if (name === "bash") {
    if (boundary?.write_intent === "none") return isSafeInspectionBash(input?.command) ? null : "read-only worker bash restricted";
    return isAllowedWorkerBash(input?.command,workspace) ? null : "worker bash must be an approved narrow compile or inspection command";
  }
  if (["edit", "write"].includes(name) && boundary?.write_intent === "production") {
    if (!validateWorkerAuthorization(root, evidence)) return "worker approval, runtime state or scope changed";
    if (!workspace) return "worker requires a reserved linked workspace";
    try {
      mapTargets(input, requested => {
        const relative = path.relative(workspace, path.resolve(workspace, requested)).split(path.sep).join("/");
        if (!safeRelative(relative) || !boundary.allowed_paths.includes(relative) ||
            !checkWorkspaceComponents(workspace, relative, { fileLeaf: true })) throw Error("worker write outside exact approved paths");
        return requested;
      });
    } catch(error) { return error.message; }
    return null;
  }
  return "worker tool not allowed under nested mutation boundary";
}

function readOnlyMcp(tool, input) {
  const direct = classifyMcpToolName(tool);
  if (direct !== "not_mcp") return direct === "read_only";
  if (tool === "write" && typeof input?.path === "string" && input.path.startsWith("xd://mcp__")) {
    return classifyMcpToolName(input.path.slice(5)) === "read_only";
  }
  return false;
}
export function evaluateNestedExplorerTool(toolName, input, boundary, root) {
  const name = String(toolName ?? "").toLowerCase();
  if (READ_TOOLS.has(name) || readOnlyMcp(name, input)) return null;
  if (name === "bash") return isSafeInspectionBash(input?.command) ? null : "nested explorer bash limited to safe inspection";
  if (boundary?.write_intent === "support_artifacts" && ["edit", "write"].includes(name)) {
    try {
      mapTargets(input,requested=>{
        if(!isOwnedSupportPath(root,boundary.allowed_paths[0],requested)) throw Error("write outside assigned support directory");
        return requested;
      });
      return null;
    } catch(error) { return error.message; }
  }
  return "tool not permitted under nested explorer mutation boundary";
}
function parentCanDelegate(agent) {
  return agent?.kind === "sub" && agent.depth === 1 && Object.hasOwn(NESTED_POLICY.roleAllowlist, agent.name);
}

/** Session-local parent ledger. The pre-spawn handler executes the reservation without awaits. */
export function createNestedLedger(max = 2) {
  const authorized = new Map();
  const slots = new Map();
  return {
    authorize(key, envelope) {
      if (authorized.has(key) || slots.has(key)) return false;
      authorized.set(key, envelope);
      return true;
    },
    admit(key) {
      if (!authorized.has(key)) return false;
      const envelope = authorized.get(key);
      // An exhausted slot is a rejected dispatch, never a queued capability.
      authorized.delete(key);
      if (slots.size >= max) return false;
      slots.set(key, { ...envelope, state: "reserved" });
      return true;
    },
    lifecycle(evt) {
      const entry = slots.get(evt?.id);
      if (!entry || !nonempty(evt?.parentToolCallId) || evt.parentToolCallId !== entry.parentToolCallId || !["started", ...TERMINAL].includes(evt?.status)) return false;
      // Absent fields are no contradiction. Core settles production slots by physical session;
      // comparing raw spellings again could strand a settled one.
      if (entry.envelope?.mutation_boundary?.write_intent !== "production" &&
          [[evt.agent, entry.envelope?.child?.role], [evt.index, entry.index], [evt.sessionFile, entry.sessionFile]]
            .some(([given, known]) => given != null && known != null && given !== known)) return false;
      if (evt.status === "started") {
        entry.state = "active";
        entry.sessionFile ??= evt.sessionFile;
        return true;
      }
      finishSupport(entry);
      slots.delete(evt.id);
      return true;
    },
    /**
     * Only support allocations may settle after start on a conclusive
     * synchronous failure. Other active slots require a lifecycle terminal.
     */
    reconcileFailure(toolCallId, failedIds = null, { startOnly = false } = {}) {
      if (!nonempty(toolCallId)) return 0;
      let released = 0;
      // Failed native preflight may exit before before_subagent_spawn. Revoke
      // only the matching task call's unconsumed grants, never a later call's.
      for (const [id, grant] of authorized) {
        if (grant.parentToolCallId !== toolCallId) continue;
        if (failedIds !== null && !failedIds.has(id)) continue;
        authorized.delete(id);
      }
      for (const [id, entry] of slots) {
        if (entry.parentToolCallId !== toolCallId || (entry.state !== "reserved" && (startOnly || !entry.support))) continue;
        if (failedIds !== null && !failedIds.has(id)) continue;
        finishSupport(entry);
        slots.delete(id);
        released++;
      }
      return released;
    },
    get authorized() { return authorized; },
    get activeCount() { return slots.size; },
    get slots() { return slots; },
  };
}


/**
 * Recover reservations on a conclusive synchronous task failure, not on a
 * generic tool error or an async schedule that may still start later.
 * A missing/ambiguous result retains the reservation (fail closed).
 */
export function reconcileFailedTaskResult(ledger, event) {
  if (event?.toolName !== "task" || !nonempty(event?.toolCallId)) return 0;
  // A running async child may not have emitted "started" at tool return.
  if (event.details?.async !== undefined) return 0;
  const results = event.details?.results;
  if (Array.isArray(results) && results.length) {
    const failures = new Set(results.filter(r =>
      nonempty(r?.id) && (r?.error || r?.aborted === true || (typeof r?.exitCode === "number" && r.exitCode !== 0))
    ).map(r => r.id));
    return failures.size ? ledger.reconcileFailure(event.toolCallId, failures) : 0;
  }
  if (event.isError !== true || !Array.isArray(event.content)) return 0;
  const message = event.content.filter(p => p?.type === "text" && typeof p.text === "string").map(p => p.text).join("\n").trim();
  if (/^Failed to start background task jobs?:/.test(message))
    return ledger.reconcileFailure(event.toolCallId, null, { startOnly: true });
  return message.startsWith("Task execution failed:") ? ledger.reconcileFailure(event.toolCallId) : 0;
}

/** One binding's handlers by event name, with the lifecycle bus topic among them.
 * `attachmentLive` tells whether the host attachment this session started under still holds. */
export function nestedDelegationHandlers(attachmentLive = () => true) {
  const handlers = {};
  const on = (name, handle) => { handlers[name] = handle; };
  const ledger = createNestedLedger();
  let nestedEnvelope = null;
  let allocation;
  let nestedTurnFinished = false;
  const coreWriterRoots=new Map();
  let attachedRoot=null;
  on("session_start",(_event,ctx)=>{
    if(ctx?.agent?.kind!=="main") return;
    attachedRoot=null;
    try { attachedRoot=attachedCoreRoot(ctx); }
    catch(error) { console.warn("core writer attach refused: "+error.message); }
  });
  // Event bus is documented as shared; missing or unmatched terminal events
  // intentionally retain reservations (fail closed, never guessed cleanup).
  on(LIFECYCLE, async event => {
    const root=coreWriterRoots.get(event?.id)||attachedRoot;
    if(root && event?.agent==="worker") {
      try {
        if(await releaseCoreWriter(root,event)) coreWriterRoots.delete(event.id);
      } catch(error) { console.warn("core delegated writer retained: "+error.message); }
    }
    // A production slot follows its reservation alone, through the callback given at spawn.
    if(ledger.slots.get(event?.id)?.envelope?.mutation_boundary?.write_intent!=="production") ledger.lifecycle(event);
  });

  on("session_shutdown", () => {
    for (const [id, slot] of ledger.slots) {
      if (!slot.support) continue;
      try { finishSupport(slot); ledger.slots.delete(id); }
      catch (error) { console.warn("nested support retained: " + error.message); }
    }
  });

  on("tool_result", (event, ctx) => {
    if (!parentCanDelegate(ctx?.agent)) return undefined;
    reconcileFailedTaskResult(ledger, event);
    return undefined;
  });

  on("before_agent_start", (event, ctx) => {
    if (parentCanDelegate(ctx?.agent)) {
      if (event?.reason === "revive") return undefined;
      // The model cannot access ctx.agent.id directly. Provide the exact
      // invocation identity needed to form its validated task envelope.
      return {
        message: {
          customType: "omp-nested-delegation-identity",
          display: false,
          content: "OMP NESTED DELEGATION: Your parent.role is " + ctx.agent.name +
            " and parent.id is " + ctx.agent.id +
            ". Pass these exact values in NESTED_DELEGATION_ENVELOPE_BEGIN JSON; never invent the ID." +
            " Allowed nested agent roles: " + NESTED_POLICY.roleAllowlist[ctx.agent.name].join(", ") + "; at most two active children.",
        },
      };
    }
    if (ctx?.agent?.kind !== "sub" || ctx.agent.depth !== 2 || !["explorer", "worker"].includes(ctx.agent.name)) return undefined;
    if (nestedTurnFinished || event?.reason === "revive") {
      // A parked/revived child must not use its former authority without a fresh parent reservation.
      nestedEnvelope = null;
      return undefined;
    }
    const e = parseNestedEnvelope(event?.prompt);
    nestedEnvelope = e && e.child?.role === ctx.agent.name && NESTED_POLICY.roleAllowlist[e.parent?.role]?.includes(e.child.role) && nestedChildId(e.parent?.id, e.delegation_id) === ctx.agent.id &&
      e.parent?.id === ctx.agent.parentId ? e : null;
    if (nestedEnvelope?.mutation_boundary?.write_intent === "support_artifacts")
      allocation = supportAllocation(ctx, nestedEnvelope);
    if(nestedEnvelope?.mutation_boundary?.write_intent==="production") {
      let workspace;
      try { workspace=attachmentLive() && delegatedRoot(ctx); }
      catch(error) { console.warn("delegated writer root withheld: "+error.message); }
      if(workspace) return {message:{customType:"omp-delegated-root",display:false,
        content:`Delegated writer root: ${workspace}. Use absolute paths there and start shell commands with cd "${workspace}" &&.`}};
    }
    return undefined;
  });

  on("agent_end", (_event, ctx) => {
    if (ctx?.agent?.kind === "sub" && ctx.agent.depth === 2 && ["explorer", "worker"].includes(ctx.agent.name)) {
      nestedTurnFinished = true;
      nestedEnvelope = null;
    }
  });

  on("tool_call", (event, ctx) => {
    const agent = ctx?.agent;
    if (agent?.kind !== "sub") return undefined; // preserve root dispatch
    if (agent.depth === 2 && ["explorer", "worker"].includes(agent.name)) {
      if (!nestedEnvelope) return deny("nested child has no verified dispatch envelope");
      // For production intent this proves the live reservation the workspace lookup below relies on.
      const coreReason=coreNestedReason(ctx.cwd,agent,ctx.sessionManager?.getSessionFile?.(),nestedEnvelope);
      if(coreReason) return deny(coreReason);
      const boundary = nestedEnvelope.mutation_boundary;
      if (boundary.write_intent === "support_artifacts" && ["write", "edit"].includes(event?.toolName?.toLowerCase())) {
        const current = supportAllocation(ctx, nestedEnvelope);
        if (!current || current.file !== allocation?.file || current.bytes !== allocation.bytes)
          return deny("no matching active nested support allocation");
      }
      const reason = agent.name === "explorer"
        ? evaluateNestedExplorerTool(event?.toolName, event?.input, boundary, ctx.cwd)
        : evaluateNestedWorkerTool(event?.toolName, event?.input, boundary, ctx.cwd, nestedEnvelope, delegatedWorkspace(ctx.cwd,agent.id));
      return reason ? deny(reason) : undefined;
    }
    if (agent.depth !== 1 || event?.toolName !== "task") return undefined;
    const raw = event?.input;
    if (!parentCanDelegate(agent)) return deny("parent role cannot delegate");
    const shapeError = validateNestedTaskBatch(raw);
    if (shapeError) return deny(shapeError);
    const items = raw.tasks;
    if (!nonempty(event?.toolCallId)) return deny("task tool call identity missing");
    const seen = new Set();
    for (const item of items) {
      // Reject correction execution before any intent-specific approval work.
      const envelope=parseNestedEnvelope(item?.task);
      const coreReason=coreNestedReason(ctx.cwd,agent,ctx.sessionManager?.getSessionFile?.(),envelope);
      if(coreReason) return deny(coreReason);
      const reason = validateNestedTask(item, agent, ctx.cwd);
      if (reason) return deny(reason);
      const id = nestedChildId(agent.id, item.name);
      if (!id || seen.has(id) || ledger.authorized.has(id) || ledger.slots.has(id)) return deny("duplicate nested child id");
      seen.add(id);
    }
    for (const [index,item] of items.entries()) ledger.authorize(nestedChildId(agent.id, item.name), {
      envelope:parseNestedEnvelope(item.task),parentToolCallId:event.toolCallId,index
    });
    return undefined;
  });

  on("before_subagent_spawn", async (event, ctx) => {
    const agent = ctx?.agent;
    if (agent?.kind !== "sub") return undefined;
    if (!parentCanDelegate(agent)) return deny("nested spawning disabled for this role/depth");
    if (!NESTED_POLICY.roleAllowlist[agent.name].includes(event?.agent) || event.invocationKind !== "task") return deny("nested child role not allowed");
    if (!nonempty(event.spawnKey) || !ledger.authorized.has(event.spawnKey)) return deny("missing validated named task dispatch");
    const authorized = ledger.authorized.get(event.spawnKey)?.envelope;
    // A validated task is not a durable grant: recheck the actual parent at spawn.
    const coreReason=coreNestedReason(ctx.cwd,agent,ctx.sessionManager?.getSessionFile?.(),authorized);
    if(coreReason) return deny(coreReason);
    if (authorized?.child?.role !== event.agent) return deny("requested role differs from authorized task");
    if (event.agent === "worker" && authorized?.mutation_boundary?.write_intent === "production" &&
        !validateWorkerAuthorization(ctx.cwd, authorized)) return deny("worker production approval failed revalidation");
    if (!ledger.admit(event.spawnKey)) return deny("parent already has two active/reserved explorers");
    const slot=ledger.slots.get(event.spawnKey);
    const boundary = slot?.envelope?.mutation_boundary;
    if(boundary?.write_intent==="production") {
      try {
        if(event.parentToolCallId!==slot.parentToolCallId || event.itemIndex!==slot.index) throw Error("worker call identity mismatch");
        if(!attachmentLive()) throw Error("the host attachment of this parent ended");
        const workspace=await reserveCoreWriter(ctx.cwd,agent,ctx.sessionManager?.getSessionFile?.(),slot.envelope,
            event.spawnKey,slot.parentToolCallId,slot.index,ledger.lifecycle);
        coreWriterRoots.set(event.spawnKey,ctx.cwd);
        return {note:`Delegated writer root: ${workspace}. Use absolute paths and explicit command cwd there.`};
      } catch(error) {
        ledger.slots.delete(event.spawnKey);
        return deny("core delegated writer: "+error.message);
      }
    }
    if (boundary?.write_intent === "support_artifacts") {
      try {
        if (event.parentToolCallId !== slot.parentToolCallId || event.itemIndex !== slot.index)
          throw Error("support call identity mismatch");
        startSupport(ctx, slot, event.spawnKey);
      } catch (error) {
        try { finishSupport(slot); ledger.slots.delete(event.spawnKey); }
        catch (cleanup) { console.warn("nested support retained: " + cleanup.message); }
        return deny("cannot prepare isolated support directory: " + error.message);
      }
    }
    return undefined;
  });
  return handlers;
}

export default function nestedDelegationGuard(pi) {
  const { session_start, session_shutdown, [LIFECYCLE]: lifecycle, ...handlers } = nestedDelegationHandlers();
  const composed = localSuite(pi, session_start);
  pi.events?.on?.(LIFECYCLE, event => composed() ? undefined : lifecycle(event));
  // Shutdown settles only support this binding allocated itself, so it never abstains.
  pi.on("session_shutdown", session_shutdown);
  for (const [name, handle] of Object.entries(handlers))
    pi.on(name, (event, ctx) => composed(ctx) ? undefined : handle(event, ctx));
}
