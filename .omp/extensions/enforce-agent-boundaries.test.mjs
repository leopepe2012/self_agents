import assert from "node:assert/strict";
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

assert.equal(blocked("planner", "write", { path: "PLAN.md" }), false);
assert.equal(blocked("planner", "edit", { path: "PLAN.md" }), false);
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
