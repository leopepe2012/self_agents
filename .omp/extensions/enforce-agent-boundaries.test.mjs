import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { after, test } from "node:test";
import { fileURLToPath, pathToFileURL } from "node:url";
import extensionFactory, {
  classifyMcpToolName,
  evaluateToolCall,
  isSafeInspectionBash,
  isAllowedWorkerBash,
} from "./enforce-agent-boundaries.mjs";

assert.equal(typeof extensionFactory, "function");

function blocked(role, tool, input = {}) {
  return Boolean(evaluateToolCall(role, tool, input));
}

assert.equal(isSafeInspectionBash("git status --short"), true);
assert.equal(isSafeInspectionBash("git diff --cached"), true);
assert.equal(isSafeInspectionBash("git -C repo rev-parse HEAD"), true);
assert.equal(isSafeInspectionBash("pwd"), true);
assert.equal(isSafeInspectionBash("git checkout main"), false);
assert.equal(isSafeInspectionBash("git status && rm -rf build"), false);
assert.equal(isSafeInspectionBash("cat README.md"), false);
assert.equal(isSafeInspectionBash("git diff | head"), false);

assert.equal(classifyMcpToolName("mcp__codegraph_explore"), "read_only");
assert.equal(classifyMcpToolName("mcp__codegraph_search"), "read_only");
assert.equal(classifyMcpToolName("mcp__codegraph_callers"), "read_only");
assert.equal(classifyMcpToolName("mcp__github_get_issue"), "read_only");
assert.equal(classifyMcpToolName("mcp__github_create_issue"), "mutating");
assert.equal(classifyMcpToolName("mcp__foo_get_and_update"), "mutating");
assert.equal(classifyMcpToolName("mcp__custom_magic"), "unknown");

assert.equal(blocked("planner", "write", { path: ".agents/plans/feature/plan.md" }), false);
assert.equal(blocked("planner", "edit", { path: ".agents/plans/feature/implementation.md" }), false);
assert.equal(blocked("planner", "write", { path: "PLAN.md" }), true);
assert.equal(blocked("planner", "write", { path: "src/main/Foo.java" }), true);
assert.equal(blocked("planner", "edit", { path: "tests/test_feature.py" }), true);
assert.equal(blocked("planner", "bash", { command: "git status --short" }), false);
assert.equal(blocked("planner", "bash", { command: "git add ." }), false);

assert.equal(blocked("code_reviewer", "write", { path: "review.md" }), true);
assert.equal(
  blocked("code_reviewer", "write", { path: "xd://mcp__codegraph_explore", content: "{}" }),
  false,
);
assert.equal(
  blocked("code_reviewer", "write", { path: "xd://mcp__github_get_issue", content: "{}" }),
  false,
);
assert.equal(
  blocked("code_reviewer", "write", { path: "xd://mcp__github_create_issue", content: "{}" }),
  true,
);
assert.equal(
  blocked("code_reviewer", "write", { path: "xd://mcp__custom_magic", content: "{}" }),
  true,
);
assert.equal(blocked("code_reviewer", "mcp__codegraph_explore", {}), false);
assert.equal(blocked("code_reviewer", "mcp__github_create_issue", {}), true);
assert.equal(blocked("code_reviewer", "bash", { command: "git diff" }), false);
assert.equal(blocked("code_reviewer", "bash", { command: "npm test" }), true);

assert.equal(blocked("req_analyzer", "write", { path: ".analysis/brief.md" }), false);
assert.equal(blocked("req_analyzer", "bash", { command: "codegraph sync" }), false);
assert.equal(blocked("explorer", "write", { path: ".codegraph/index.json" }), false);
assert.equal(blocked("explorer", "edit", { path: ".analysis/findings.md" }), false);
assert.equal(blocked("explorer", "bash", { command: "codegraph sync" }), false);
assert.equal(blocked("thinker", "write", { path: "x.md" }), true);
assert.equal(
  blocked("thinker", "write", { path: "xd://mcp__codegraph_explore", content: "{}" }),
  false,
);
assert.equal(
  blocked("thinker", "write", { path: "xd://mcp__github_update_issue", content: "{}" }),
  true,
);

assert.equal(blocked("tester", "write", { path: "src/test/FooTest.java" }), false);
assert.equal(blocked("tester", "bash", { command: "mvn test" }), false);
assert.equal(blocked("implementer", "edit", { path: "src/main/Foo.java" }), false);

assert.equal(blocked("worker", "edit", { path: "src/x.py" }), false);
assert.equal(blocked("worker", "write", { path: "README.md" }), false);
assert.equal(blocked("worker", "mcp__github_update_file", {}), true);
assert.equal(blocked("worker", "write", { path: "xd://mcp__github_create_issue", content: "{}" }), true);
assert.equal(blocked("worker", "mcp__github_get_issue", {}), false);
assert.equal(blocked("worker", "bash", { command: "git push origin main" }), true);
assert.equal(blocked("worker", "bash", { command: "git -C . push origin main" }), true);
assert.equal(blocked("worker", "bash", { command: "python -c 'print(1)'" }), true);
assert.equal(blocked("worker", "bash", { command: "curl https://example.com" }), true);
assert.equal(blocked("worker", "bash", { command: "git diff --output=/tmp/out" }), true);
assert.equal(blocked("worker", "bash", { command: "rg --pre=evil x ." }), true);
assert.equal(blocked("worker", "write", { path: "xd://custom_service", content: "{}" }), true);
assert.equal(isAllowedWorkerBash("mvn -q -DskipTests compile"), true);
assert.equal(isAllowedWorkerBash("node --check src/index.js"), true);
assert.equal(blocked("worker", "bash", { command: "git diff" }), false);

console.log("OMP agent boundary guard tests passed");

test("p1-v002: swapped roles, unmarked writers, direct runtime edits and aliases are denied with a remedy", () => {
  const denied = (role, tool, input) => {
    const reason = evaluateToolCall(role, tool, input);
    assert.equal(typeof reason, "string", `${role || "<unmarked>"} ${tool} ${input?.path ?? ""} must be denied`);
    assert.match(reason, /approv|scope|role|phase|amend|inspect|assign|remedy|correct/i);
    return reason;
  };
  denied("tester", "write", { path: "src/main/Foo.java" });
  denied("tester", "edit", { path: "src/main/Foo.java" });
  denied("implementer", "write", { path: ".agents/tests/test_x.py" });
  denied("implementer", "edit", { path: "docs/verification.md" });
  denied("", "write", { path: "src/main/Foo.java" });
  denied("unknown", "edit", { path: "src/main/Foo.java" });
  denied("worker", "write", { path: "src/main/Foo.java" });
  denied("implementer", "write", { path: ".agents/orchestration/runtime/wf.json" });
  denied("tester", "edit", { path: ".agents/orchestration/runtime/wf.json" });
  denied("worker", "write", { path: ".agents/orchestration/runtime/wf-evidence/request.json" });
  denied("implementer", "write", { path: "src/../.agents/orchestration/runtime/wf.json" });
  // Valid scoped roles remain usable.
  assert.equal(blocked("implementer", "edit", { path: "src/main/Foo.java" }), false);
  assert.equal(blocked("tester", "write", { path: "src/test/FooTest.java" }), false);
  assert.equal(blocked("code_reviewer", "bash", { command: "git diff" }), false);
});

test("p1-v002: planner plan-directory writes and loaded guard agree with standalone policy", async () => {
  const handlers = new Map();
  extensionFactory({ on: (name, callback) => handlers.set(name, callback) });
  const hook = handlers.get("tool_call");
  const ctx = { cwd: process.cwd(), agent: { kind: "sub", name: "planner" } };
  const loaded = (toolName, input) => hook({ toolName, input, toolCallId: "planner-check" }, ctx);
  assert.equal(await loaded("write", { path: ".agents/plans/feature/plan.md", content: "# plan\n" }), undefined);
  const rootPlan = await loaded("write", { path: "PLAN.md", content: "# plan\n" });
  assert.equal(rootPlan?.block, true);
  assert.match(rootPlan.reason, /path|scope|remedy|approv/i);
  const source = await loaded("write", { path: "src/main/Foo.java", content: "class Foo {}\n" });
  assert.equal(source?.block, true);
  const tests = await loaded("edit", { path: "tests/test_feature.py", input: "x" });
  assert.equal(tests?.block, true);
  for (const [tool, input] of [
    ["write", { path: "PLAN.md", content: "# plan\n" }],
    ["write", { path: "src/main/Foo.java", content: "x" }],
    ["edit", { path: "tests/test_feature.py", input: "x" }],
  ]) {
    assert.equal(Boolean(await loaded(tool, input)), Boolean(evaluateToolCall("planner", tool, input)),
      `${tool} ${input.path} must agree with evaluateToolCall`);
  }
});

test("p1-v002: non-main host bridge entrypoints and knowledge_operations imports are denied with a remedy", () => {
  const commands = [
    "python .agents/scripts/knowledge_runtime.py --host-server",
    "python .agents/scripts/knowledge_runtime.py --host-operation inspect",
    "python .agents/scripts/knowledge_runtime.py --host-operation=inspect",
    "python -c 'import knowledge_operations'",
    "python -c \"from knowledge_operations import main\"",
    "python -c \"__import__('knowledge_operations')\"",
    "python -m tester_stage open --workflow-id wf-test",
    "python .agents/scripts/tester_stage.py close --workflow-id wf-test",
    "python -m tester_stage abandon --workflow-id wf-test",
    "python .agents/scripts/knowledge_operations.py --root .",
    "python .agents/scripts/knowledge_snapshot.py",
    "python .agents/scripts/knowledge_transition.py",
    "python .agents/scripts/knowledge_activation.py",
    "python .agents/scripts/knowledge_return_correction.py",
    "python .agents/scripts/knowledge_worktree.py",
    "python .agents/scripts/runtime_state_publication.py",
    "python -m knowledge_operations",
    "python -m knowledge_runtime --host-server",
    "PYTHONPATH=. python -c 'import knowledge_snapshot'",
    "python -c \"import tester_stage\"",
    "bash -c 'python .agents/scripts/knowledge_runtime.py --host-server'",
    "python - <<'EOF'\nimport knowledge_operations\nEOF",
  ];
  const remedy = /main|request approval|amend scope|correct role|inspect unresolved|remedy/i;
  for (const role of ["worker", "implementer", "tester", "code_reviewer", "planner"]) {
    for (const command of commands) {
      const reason = evaluateToolCall(role, "bash", { command });
      assert.equal(typeof reason, "string", `${role} ${command} must be denied`);
      assert.match(reason, remedy, `${role} denial must name a remedy: ${reason}`);
    }
  }
  for (const tool of ["create_workflow", "put_evidence", "inspect", "submit", "operation",
    "tester_stage", "tester-stage", "native_event", "delegated_writer",
    "knowledge_dispatch_arm"]) {
    const reason = evaluateToolCall("implementer", tool, { workflow_id: "wf-test" });
    assert.equal(typeof reason, "string", `${tool} host bridge must be denied`);
    assert.match(reason, /main host operation|child bridge access/);
  }
});

test("CR-002: authorized source edits, docs and read tools mentioning host text are allowed", async () => {
  const patch = "*** Begin Patch\n*** Update File: .agents/scripts/knowledge_operations.py\n@@\n"
    + "+text = 'python .agents/scripts/knowledge_runtime.py --host-server'\n"
    + "+import knowledge_operations\n*** End Patch";
  const mention = "python .agents/scripts/knowledge_runtime.py --host-server\nimport knowledge_operations";
  assert.equal(blocked("implementer", "edit", { path: ".agents/scripts/knowledge_operations.py", input: patch }), false);
  assert.equal(blocked("worker", "write", { path: ".agents/scripts/knowledge_operations.py", content: mention }), false);
  assert.equal(blocked("implementer", "edit", { path: "docs/operations.md", content: mention }), false);
  assert.equal(blocked("code_reviewer", "read", { path: "docs/operations.md", query: mention }), false);
  assert.equal(blocked("planner", "grep", { pattern: "from knowledge_operations import", path: "docs" }), false);
  for (const command of [
    "git diff -- .agents/scripts/knowledge_operations.py",
    "git commit -m \"import knowledge_operations; --host-server\"",
    "rg \"from knowledge_operations import\" docs .agents/scripts",
    "echo \"python .agents/scripts/knowledge_runtime.py --host-server\"",
    "python .agents/scripts/knowledge_runtime.py --help",
    "python .agents/scripts/tester_stage.py summary --workflow-id wf-test",
    "python -c 'print(\"import knowledge_operations\")'",
    "python -c '# import knowledge_operations\nprint(1)'",
  ]) {
    assert.equal(blocked("implementer", "bash", { command }), false, command + " is documentation or read-only inspection");
  }
  const handlers = new Map();
  extensionFactory({ on: (name, callback) => handlers.set(name, callback) });
  const hook = handlers.get("tool_call");
  const writer = { cwd: process.cwd(), agent: { kind: "sub", name: "implementer", depth: 1 } };
  assert.equal(await hook({ toolName: "edit", input: { path: ".agents/scripts/knowledge_operations.py", input: patch },
    toolCallId: "cr002-edit" }, writer), undefined);
  assert.equal(await hook({ toolName: "write", input: { path: "docs/operations.md", content: mention },
    toolCallId: "cr002-doc" }, writer), undefined);
  const reviewer = { cwd: process.cwd(), agent: { kind: "sub", name: "code_reviewer", depth: 1 } };
  assert.equal(await hook({ toolName: "read", input: { path: "docs/operations.md" },
    toolCallId: "cr002-read" }, reviewer), undefined);
  const denied = await hook({ toolName: "bash",
    input: { command: "python .agents/scripts/knowledge_runtime.py --host-server" }, toolCallId: "cr002-deny" }, writer);
  assert.equal(denied?.block, true);
  assert.match(denied.reason, /main host operation|child bridge access/);
});

// VP-015 / REQ-010 / AC32 through the loaded extension hook: main is unrestricted
// outside any worktree's runtime tree, a runtime target refuses the whole batch,
// opaque mutations and internal host paths are refused for main too.
const P2V015_RUNTIME = ".agents/orchestration/runtime";
function p2v015Root(t) {
  const base = fs.realpathSync.native(fs.mkdtempSync(path.join(os.tmpdir(), "p2-v015-")));
  t.after(() => fs.rmSync(base, { recursive: true, force: true }));
  const root = path.join(base, "repo");
  fs.mkdirSync(root, { recursive: true });
  const git = args => execFileSync("git", args, { cwd: root, encoding: "utf8", stdio: ["ignore", "pipe", "pipe"] });
  git(["init", "-q"]);
  git(["config", "user.email", "p2v015@example.test"]);
  git(["config", "user.name", "p2v015"]);
  const write = (ref, text) => {
    fs.mkdirSync(path.dirname(path.join(root, ref)), { recursive: true });
    fs.writeFileSync(path.join(root, ref), text);
  };
  for (const ref of ["src/a.py", "src/b.py", "src/app.py", "docs/note.md", "src/n.ipynb",
    ".agents/orchestration/runtime-archive/keep.json"]) write(ref, "x = 1\n");
  git(["add", "-A"]);
  git(["-c", "commit.gpgsign=false", "commit", "-q", "-m", "fixture"]);
  write(`${P2V015_RUNTIME}/wf-x.json`, "{}\n");
  const linked = path.join(base, "linked");
  git(["worktree", "add", "-q", "-b", "p2v015-linked", linked]);
  const linkedRuntime = path.join(linked, P2V015_RUNTIME);
  fs.mkdirSync(linkedRuntime, { recursive: true });
  fs.writeFileSync(path.join(linkedRuntime, "wf-linked.json"), "{}\n");
  fs.symlinkSync(linkedRuntime, path.join(root, "src", "rt-alias"), "junction");
  fs.symlinkSync(path.join(root, "src"), path.join(root, "docs", "src-alias"), "junction");
  const handlers = new Map();
  extensionFactory({ on: (name, callback) => handlers.set(name, callback) });
  const hook = handlers.get("tool_call");
  const main = { cwd: root, agent: { kind: "main" } };
  const call = (toolName, input) => hook({ toolName, input, toolCallId: `p2v015-${toolName}` }, main);
  return { root, linked, linkedRuntime, call };
}
const p2v015Patch = (...names) => "*** Begin Patch\n"
  + names.map(name => `*** Update File: ${name}\n@@\n+x\n`).join("") + "*** End Patch";
function p2v015Batches(target, first = "src/a.py") {
  return {
    edit: ["edit", { path: target, content: "x" }],
    write: ["write", { path: target, content: "x" }],
    "edit batch": ["edit", { edits: [{ path: first, content: "x" }, { path: target, content: "x" }] }],
    "edit patch": ["edit", { input: p2v015Patch(first, target) }],
    apply_patch: ["apply_patch", { input: p2v015Patch(first, target) }],
    delete: ["apply_patch", { input: `*** Begin Patch\n*** Update File: ${first}\n@@\n+x\n*** Delete File: ${target}\n*** End Patch` }],
    move: ["edit", { path: first, rename: target }],
    ast_edit: ["ast_edit", { path: target, ops: [{ pat: "a", out: "b" }] }],
    notebook_edit: ["notebook_edit", { path: target, edits: [] }],
    rename_file: ["lsp", { action: "rename_file", file: first, new_name: target, apply: true }],
  };
}
const p2v015Allowed = (result, label) => assert.notEqual(result?.block, true,
  `Phase 2 behavior missing: main must run outside runtime without a grant (${label}): ${result?.reason}`);
function p2v015Denied(result, pattern, label) {
  assert.equal(result?.block, true, `Phase 2 behavior missing: ${label} must be refused for main`);
  assert.match(result.reason, pattern, `Phase 2 behavior missing: ${label} must name the policy: ${result.reason}`);
}

test("p2-v015: main hook passes resolved edits outside runtime with no grant, including the runtime-archive sibling", async t => {
  const f = p2v015Root(t);
  for (const target of ["src/app.py", "docs/note.md", "src/n.ipynb", path.join(f.root, "src/b.py"),
    ".agents/orchestration/runtime-archive/keep.json", ".AGENTS/Orchestration/Runtime-Archive/keep.json",
    "docs/src-alias/b.py"]) {
    for (const [label, [tool, input]] of Object.entries(p2v015Batches(target)))
      p2v015Allowed(await f.call(tool, input), `${label} ${target}`);
  }
});

test("p2-v015: main hook refuses a batch containing any runtime target of any worktree through every alias", async t => {
  const f = p2v015Root(t);
  const runtimeTargets = {
    "own runtime": `${P2V015_RUNTIME}/wf-x.json`,
    "case alias": ".AGENTS/Orchestration/RUNTIME/wf-x.json",
    "nonexistent child": `${P2V015_RUNTIME}/new/deep/child.json`,
    "absolute own runtime": path.join(f.root, P2V015_RUNTIME, "wf-x.json"),
    "linked worktree runtime": path.join(f.linkedRuntime, "wf-linked.json"),
    "junction into linked runtime": "src/rt-alias/wf-linked.json",
    "junction nonexistent child": "src/rt-alias/not-yet/child.json",
  };
  for (const [name, target] of Object.entries(runtimeTargets))
    for (const [label, [tool, input]] of Object.entries(p2v015Batches(target)))
      p2v015Denied(await f.call(tool, input), /runtime/i, `${label} to ${name}`);
  assert.equal(fs.readFileSync(path.join(f.linkedRuntime, "wf-linked.json"), "utf8"), "{}\n");
});

test("p2-v015: main hook refuses explicit runtime paths in bash and keeps ordinary bash open", async t => {
  const f = p2v015Root(t);
  const linkedFile = path.join(f.linkedRuntime, "wf-linked.json").replaceAll("\\", "/");
  for (const command of [
    `cat ${P2V015_RUNTIME}/wf-x.json`,
    `mcp__codegraph_explore '${P2V015_RUNTIME}/wf-x.json'`,
    `printf x > ${P2V015_RUNTIME}/wf-x.json`,
    `rm -f ${P2V015_RUNTIME}/wf-x.json`,
    `cp src/a.py ${P2V015_RUNTIME}/new/copy.json`,
    "sed -i s/a/b/ .AGENTS/ORCHESTRATION/RUNTIME/wf-x.json",
    `cd src && mv a.py ../${P2V015_RUNTIME}/moved.json`,
    `echo x | tee "${linkedFile}"`,
  ]) p2v015Denied(await f.call("bash", { command }), /runtime/i, `bash ${command}`);
  for (const command of ["git status --short", "node --test tests/test_probe.mjs", "printf x > src/a.py",
    "printf x > .agents/orchestration/runtime-archive/out.json"])
    p2v015Allowed(await f.call("bash", { command }), `bash ${command}`);
});

test("p2-v015: main hook refuses opaque mutations, MCP, xd and IntelliJ wrappers and internal host paths", async t => {
  const f = p2v015Root(t);
  for (const [label, tool, input] of [
    ["lsp code_actions apply", "lsp", { action: "code_actions", file: "src/app.py", line: 1, apply: true, query: "import" }],
    ["lsp rename without preview", "lsp", { action: "rename", file: "src/app.py", line: 1, symbol: "x", new_name: "y" }],
    ["mcp intellij rename refactoring", "mcp__intellij_rename_refactoring", { pathInProject: "src/app.py", symbolName: "x", newName: "y" }],
    ["mcp intellij reformat", "mcp__intellij_reformat_file", { path: "src/app.py" }],
    ["xd intellij rename refactoring", "write", { path: "xd://mcp__intellij_rename_refactoring", content: "{}" }],
    ["xd unknown mutating device", "write", { path: "xd://mcp__intellij_execute_run_configuration", content: "{}" }],
  ]) p2v015Denied(await f.call(tool, input), /preview|opaque|undetermined|determin/i, label);
  p2v015Denied(await f.call("mcp__intellij_replace_text_in_file",
    { pathInProject: `${P2V015_RUNTIME}/wf-x.json`, oldText: "{}", newText: "[]" }), /runtime/i,
  "intellij replace_text_in_file in runtime");
  p2v015Denied(await f.call("mcp__intellij_create_new_file",
    { pathInProject: "src/rt-alias/not-yet/new.json", text: "{}" }), /runtime/i,
  "intellij create_new_file through a junction into runtime");
  p2v015Allowed(await f.call("mcp__intellij_replace_text_in_file",
    { pathInProject: "src/app.py", oldText: "x", newText: "y" }), "intellij replace_text_in_file outside runtime");
  for (const [tool, input] of [["mcp__intellij_get_file_text_by_path", { pathInProject: "src/app.py" }],
    ["mcp__codegraph_explore", { query: "x" }], ["write", { path: "xd://mcp__codegraph_explore", content: "{}" }],
    ["lsp", { action: "rename", file: "src/app.py", line: 1, symbol: "x", new_name: "y", apply: false }]])
    p2v015Allowed(await f.call(tool, input), `read-only or preview ${tool}`);
  for (const command of [
    "python .agents/scripts/knowledge_runtime.py --host-server",
    "python .agents/scripts/knowledge_runtime.py --host-operation inspect",
    "python -c \"import knowledge_operations\"",
    "python -m knowledge_operations",
    "python .agents/scripts/runtime_state_publication.py",
  ]) p2v015Denied(await f.call("bash", { command }), /host|bridge|internal/i, `main bash ${command}`);
  p2v015Allowed(await f.call("bash", { command: "python .agents/scripts/knowledge_runtime.py --help" }), "host help text");
});

test("p2-v015: child hook still applies role and path limits while main is unrestricted", async t => {
  const f = p2v015Root(t);
  const handlers = new Map();
  extensionFactory({ on: (name, callback) => handlers.set(name, callback) });
  const hook = handlers.get("tool_call");
  // Implementer/tester/planner/worker children are "routed": the core extension (not loaded here)
  // vouches for their runtime and test targets, so the static hook intentionally defers those.
  // An unrouted explorer (depth 1) has no such vouching and exercises the static path limits.
  const mk = (name, depth = 1) => ({ cwd: f.root, agent: { kind: "sub", name, depth, id: `p2v015-${name}` } });
  const run = (agent, toolName, input) => hook({ toolName, input, toolCallId: "p2v015-child" }, agent);
  const explorer = mk("explorer");
  const runtime = await run(explorer, "write", { path: `${P2V015_RUNTIME}/wf-x.json`, content: "x" });
  assert.equal(runtime?.block, true, "unrouted child write into the orchestration runtime must be blocked");
  assert.match(runtime.reason, /path|scope|approv/i, "runtime denial must name the path-scope remedy");
  assert.equal((await run(explorer, "write", { path: "src/a.py", content: "x" }))?.block, true,
    "explorer write outside .analysis/.codegraph must be blocked");
  assert.equal(await run(explorer, "write", { path: ".analysis/note.md", content: "x" }), undefined,
    "explorer write inside .analysis must stay allowed");
  assert.equal((await run(mk("code_reviewer"), "write", { path: "review.md", content: "x" }))?.block, true,
    "code_reviewer is return-only and must not write workspace files");
  assert.equal((await run(mk("planner"), "write", { path: "src/main/Foo.java", content: "x" }))?.block, true,
    "planner write outside .agents/plans must be blocked");
  assert.equal((await run(mk("implementer"), "bash", { command: "python -c \"import knowledge_operations\"" }))?.block, true,
    "child bridge import must be blocked");
  assert.equal(await run(mk("implementer"), "write", { path: "src/app.py", content: "x" }), undefined,
    "implementer source write must stay allowed");
});

// VP-016 / VP-017 / REQ-012: the TARGETS: declaration and its batch decision belong to the
// core task guard (before_subagent_spawn, native start/session); this hook never sees
// main's task text. What it owns stays the same after the grant tools are removed: no
// reader needs a declaration, every child keeps role/path-kind limits and the host
// bridge stays closed, and a tester runs its tests through plain bash.
const p2v016Hook = () => {
  const handlers = new Map();
  extensionFactory({ on: (name, callback) => handlers.set(name, callback) });
  return handlers.get("tool_call");
};
const p2v016Child = (name, id = `p2v016-${name}`, depth = 1) =>
  ({ cwd: process.cwd(), agent: { kind: "sub", name, depth, id } });

test("p2-v016: readers need no declaration and writer roles keep unrouted path-kind limits in the loaded hook", async () => {
  const hook = p2v016Hook();
  const run = (name, toolName, input) => hook({ toolName, input, toolCallId: `p2v016-${name}-${toolName}` }, p2v016Child(name));
  for (const name of ["code_reviewer", "thinker"])
    assert.equal(await run(name, "read", { path: "src/a.py" }), undefined, `${name} read needs no TARGETS line`);
  assert.equal((await run("code_reviewer", "write", { path: "src/a.py", content: "x" }))?.block, true);
  // Static (unrouted) limits that the declaration can only narrow, never widen.
  for (const [role, target] of [["tester", "src/a.py"], ["implementer", "tests/test_a.py"], ["worker", "tests/test_a.py"],
    ["planner", "src/a.py"], ["implementer", ".agents/orchestration/runtime/wf-x.json"],
    ["tester", ".agents/orchestration/runtime/wf-x.json"], ["planner", ".agents/orchestration/runtime/wf-x.json"]]) {
    const reason = evaluateToolCall(role, "write", { path: target, content: "x" });
    assert.equal(typeof reason, "string", `${role} write ${target} must stay denied by the static policy`);
    assert.match(reason, /path|scope|approv|remedy|role/i, `${role} ${target}: ${reason}`);
  }
  for (const [role, target] of [["implementer", "src/a.py"], ["tester", "tests/test_a.py"], ["planner", ".agents/plans/demo/spec.md"],
    ["worker", "docs/note.md"]])
    assert.equal(evaluateToolCall(role, "write", { path: target, content: "x" }), null, `${role} write ${target} stays allowed`);
});

test("p2-v016: host operation tools stay closed to every writer and reader role", async () => {
  const hook = p2v016Hook();
  for (const role of ["implementer", "tester", "worker", "planner", "code_reviewer"]) {
    for (const tool of ["create_workflow", "put_evidence", "inspect", "submit", "operation", "tester_stage",
      "native_event", "delegated_writer", "knowledge_dispatch_arm"]) {
      const reason = evaluateToolCall(role, tool, { workflow_id: "wf-test" });
      assert.equal(typeof reason, "string", `${role} ${tool} must be denied`);
      assert.match(reason, /main host operation|child bridge access/);
      const loaded = await hook({ toolName: tool, input: { workflow_id: "wf-test" }, toolCallId: `p2v016-${role}-${tool}` },
        p2v016Child(role));
      assert.equal(loaded?.block, true, `${role} ${tool} must be denied by the loaded hook`);
    }
  }
});

test("p2-v017: a tester at configured full runs test and runtime commands but keeps bridge and path-kind limits", async () => {
  const hook = p2v016Hook();
  const tester = p2v016Child("tester");
  const commands = ["node --test tests/test_probe.mjs",
    "python -m unittest discover -s .agents/tests -p test_knowledge_recovery.py -k p1_v007 -v",
    "mvn test", "npm test", "cat .agents/orchestration/runtime/x.json",
    "printf x > .agents/orchestration/runtime/x.json", "rm -f .agents/orchestration/runtime/x.json",
    "mcp__codegraph_explore '.agents/orchestration/runtime/x.json'"];
  for (const command of commands) {
    assert.equal(evaluateToolCall("tester", "bash", { command }), null, `${command} must not need a verify grant`);
    assert.equal(await hook({ toolName: "bash", input: { command }, toolCallId: "p2v017-bash" }, tester), undefined,
      `${command} must pass the loaded hook for an admitted tester`);
  }
  for (const command of ["python .agents/scripts/knowledge_runtime.py --host-server",
    "python -c \"import knowledge_operations\"", "python -m tester_stage open --workflow-id wf-x"]) {
    const reason = evaluateToolCall("tester", "bash", { command });
    assert.equal(typeof reason, "string", `${command} must stay denied`);
    assert.match(reason, /main host operation|child bridge access/);
    assert.equal((await hook({ toolName: "bash", input: { command }, toolCallId: "p2v017-bridge" }, tester))?.block, true);
  }
  // Out-of-kind writes stay denied without routing; a test target stays allowed.
  for (const toolName of ["edit", "write"]) {
    const input = { path: ".agents/orchestration/runtime/x.json", content: "x", oldText: "{}", newText: "x" };
    assert.equal(typeof evaluateToolCall("tester", toolName, input), "string");
  }
  assert.equal(typeof evaluateToolCall("tester", "write", { path: "src/a.py", content: "x" }), "string");
  assert.equal(evaluateToolCall("tester", "write", { path: "tests/test_probe.mjs", content: "x" }), null);
});

// cg-access: independent controls for the loaded boundary when no core pin exists.
const cgExplore = "mcp__codegraph_explore";
const cgLoaded = (name, command, depth = 1) => p2v016Hook()(
  { toolName: "bash", input: { command }, toolCallId: `cg-${name}-${depth}` }, p2v016Child(name, `cg-${name}`, depth));

test("cg-access: PRE-O-005 control: the loaded boundary grants no CodeGraph shell exception without a live pin", async () => {
  const rows = [["worker", /worker bash/], ["thinker", /runtime read-only/], ["uiux_designer", /runtime read-only/],
    ["code_reviewer", /code_reviewer bash/]];
  const failed = [];
  for (const [name, reason] of rows)
    for (const [command, depth] of [[`${cgExplore} x`, 1], [`${cgExplore} --help`, 1], [`${cgExplore} x`, 2]]) {
      // A depth-one code_reviewer may query under inspect; its positives and fallback negatives are role-bash: rows.
      if (name === "code_reviewer" && depth === 1) continue;
      const verdict = await cgLoaded(name, command, depth);
      if (verdict?.block !== true || !reason.test(verdict.reason))
        failed.push(`${name} depth ${depth} ${command}: ${JSON.stringify(verdict)}`);
    }
  assert.deepEqual(failed, []);
});

test("cg-access: PRE-O-005 loaded boundary refusals tell read-only agents what to do instead", async () => {
  const failed = [];
  for (const name of ["thinker", "uiux_designer"]) {
    const reason = (await cgLoaded(name, `${cgExplore} x`))?.reason ?? "allowed";
    if (!/\bbash\b/.test(reason) || !/\b(read|grep|main)\b/i.test(reason.replace(/read[ -]only/gi, "")))
      failed.push(`${name}: ${reason}`);
  }
  assert.deepEqual(failed, []);
});

// ---- role-bash: the standalone boundary hook for a depth-one code_reviewer (PRE-001; red until the policy ships) ----
// One temporary copy of the script and extension trees per policy, each with its own .omp/bash-policy.json.
const rbCleanups = [];
after(() => { for (const fn of rbCleanups.splice(0)) fn(); });
const RB_INVALID = {
  absent: null, "malformed JSON": '{"planner":',
  incomplete: { planner: "inspect", worker: "inspect", implementer: "full", code_reviewer: "inspect" },
  "extra role": { planner: "inspect", worker: "inspect", implementer: "full", tester: "full", code_reviewer: "inspect", thinker: "inspect" },
  "unknown level": { planner: "root", worker: "inspect", implementer: "full", tester: "full", code_reviewer: "inspect" },
  "reviewer full": { planner: "inspect", worker: "inspect", implementer: "full", tester: "full", code_reviewer: "full" },
  "reviewer codegraph": { planner: "inspect", worker: "inspect", implementer: "full", tester: "full", code_reviewer: "codegraph" },
};
const rbValid = { planner: "inspect", worker: "inspect", implementer: "full", tester: "full", code_reviewer: "inspect" };
async function rbReviewer(policy) {
  const base = fs.realpathSync.native(fs.mkdtempSync(path.join(os.tmpdir(), "role-bash-")));
  rbCleanups.push(() => fs.rmSync(base, { recursive: true, force: true }));
  const repo = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "../..");
  const tree = path.join(base, "tree");
  for (const ref of [".agents/scripts", ".omp/extensions"]) fs.cpSync(path.join(repo, ref), path.join(tree, ref), { recursive: true });
  if (policy !== null) {
    fs.mkdirSync(path.join(tree, ".omp"), { recursive: true });
    fs.writeFileSync(path.join(tree, ".omp/bash-policy.json"), typeof policy === "string" ? policy : JSON.stringify(policy));
  }
  const cwd = path.join(base, "repo");
  fs.mkdirSync(path.join(cwd, ".codegraph"), { recursive: true });
  fs.mkdirSync(path.join(cwd, "src"));
  fs.writeFileSync(path.join(cwd, ".codegraph/codegraph.db"), "");
  const { default: factory } = await import(pathToFileURL(path.join(tree, ".omp/extensions/enforce-agent-boundaries.mjs")).href);
  const handlers = new Map();
  factory({ on: (name, callback) => handlers.set(name, callback) });
  const hook = handlers.get("tool_call");
  let seq = 0;
  return (command, { depth = 1, fields = {}, tool = "bash", input } = {}) => hook({ toolName: tool,
    input: input ?? { command, ...fields }, toolCallId: `rb-${++seq}` },
  { cwd, agent: { kind: "sub", name: "code_reviewer", depth, id: "rb-reviewer" } });
}
const rbFixtures = new Map();
const rbFixture = (key, policy) => {
  if (!rbFixtures.has(key)) rbFixtures.set(key, rbReviewer(policy));
  return rbFixtures.get(key);
};
const rbRows = async rows => {
  const failed = [];
  for (const [label, check] of rows) {
    try { await check(); } catch (error) { failed.push(`${label} -> ${String(error.message).split("\n")[0]}`); }
  }
  assert.ok(rows.length && !failed.length, `${failed.length}/${rows.length} rows failed\n${failed.join("\n")}`);
};
const rbLegacy = ["git status", "pwd", "git diff --output=x", "git diff --ext-diff", "git grep -Osh x", "git diff --out*",
  "git diff *.js", "git grep -e -- -O*", "git grep --textconv x", "git status --help", "git log --show-signature"];
const rbViews = ["cat README.md", "ls -la", "rg -n x", "cat *.md", `${cgExplore} x`, `${cgExplore} --help`];

test("role-bash: PRE-O-003 the loaded boundary lets a depth-one reviewer view and query under valid inspect", async () => {
  const ask = await rbFixture("valid", rbValid);
  await rbRows([
    ...rbViews.map(command => [command, async () => assert.equal(await ask(command), undefined)]),
    ["query envelope", async () => assert.equal(await ask(`${cgExplore} x`, { fields: { i: "Querying index", timeout: 30, pty: false } }), undefined)],
    ["view envelope", async () => assert.equal(await ask("ls -la", { fields: { async: false, pty: false, cwd: null } }), undefined)],
  ]);
});

test("role-bash: CR-004 standalone reviewer runtime queries are refused by the runtime check", async () => {
  const ask = await rbFixture("valid", rbValid);
  const verdict = await ask(`${cgExplore} '.agents/orchestration/runtime/x.json'`);
  assert.equal(verdict?.block, true);
  assert.match(verdict.reason, /runtime|orchestration/i);
});

test("role-bash: PRE-O-003 control: legacy Git and pwd accepts pass with any fields under valid and invalid policies", async () => {
  const rows = [];
  for (const [kind, policy] of [["valid", rbValid], ...Object.entries(RB_INVALID)]) {
    const ask = await rbFixture(kind, policy);
    for (const command of rbLegacy)
      for (const fields of [{}, { pty: true }, { env: { A: "1" }, cwd: "..", async: true }])
        rows.push([`${kind} ${command} ${JSON.stringify(fields)}`, async () => assert.equal(await ask(command, { fields }), undefined)]);
  }
  await rbRows(rows);
});

test("role-bash: PRE-O-003 control: composition, build commands, writes and depth-two calls stay refused", async () => {
  const ask = await rbFixture("valid", rbValid);
  await rbRows([
    ...["npm test", "mvn compile", "ls && pwd", "ls > out", "rg -nz x", "git diff HEAD~1 | cat"].map(command =>
      [command, async () => assert.equal((await ask(command))?.block, true)]),
    ...["cat README.md", `${cgExplore} x`].map(command =>
      [`depth two ${command}`, async () => assert.equal((await ask(command, { depth: 2 }))?.block, true)]),
    ["write", async () => assert.equal((await ask(null, { tool: "write", input: { path: "src/a.py", content: "x" } }))?.block, true)],
  ]);
});

test("role-bash: PRE-O-003 an invalid policy gives a reviewer no view or query and the refusal says fallback", async () => {
  const rows = [];
  for (const [kind, policy] of Object.entries(RB_INVALID)) {
    const ask = await rbFixture(kind, policy);
    for (const command of rbViews) rows.push([`${kind} ${command}`, async () => {
      const verdict = await ask(command);
      assert.equal(verdict?.block, true, "allowed");
      for (const pattern of [/code_reviewer/, /fallback/i, /\.omp\/bash-policy\.json/])
        assert.match(verdict.reason, pattern, `${pattern} missing in: ${verdict.reason}`);
    }]);
  }
  await rbRows(rows);
});

test("role-bash: PRE-O-004 a valid-policy reviewer refusal names role, level, file and remedy; syntax only for explore input", async () => {
  const ask = await rbFixture("valid", rbValid);
  const usage = /only one literal mcp__codegraph_explore call is allowed in bash/;
  await rbRows([
    ...["npm test", "ls && pwd", "mcp__codegraph_search x"].map(command => [command, async () => {
      const verdict = await ask(command);
      assert.equal(verdict?.block, true, "allowed");
      for (const pattern of [/code_reviewer/, /\binspect\b/, /\.omp\/bash-policy\.json/, /\b(restart|raise|edit|set)\b/i])
        assert.match(verdict.reason, pattern, `${pattern} missing in: ${verdict.reason}`);
      assert.doesNotMatch(verdict.reason, usage);
    }]),
    ["malformed explore", async () => {
      const verdict = await ask(`${cgExplore} x | cat`);
      assert.equal(verdict?.block, true, "allowed");
      assert.match(verdict.reason, usage);
      assert.match(verdict.reason, /\bbash\b/);
    }],
  ]);
});
