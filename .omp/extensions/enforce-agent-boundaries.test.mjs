import assert from "node:assert/strict";
import { test } from "node:test";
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
    "python .agents/scripts/knowledge_recovery_control.py",
    "python .agents/scripts/knowledge_return_correction.py",
    "python .agents/scripts/knowledge_finalization.py",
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
  for (const tool of ["authorize_scope", "create_workflow", "put_evidence", "inspect", "submit", "operation",
    "tester_stage", "tester-stage", "record_decision", "native_event", "delegated_writer",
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
