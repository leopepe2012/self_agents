import assert from "node:assert/strict";
import extensionFactory, {
  evaluateToolCall,
  isSafeInspectionBash,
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

assert.equal(blocked("planner", "write", { path: "PLAN.md" }), false);
assert.equal(blocked("planner", "edit", { path: "PLAN.md" }), false);
assert.equal(blocked("planner", "bash", { command: "git status --short" }), false);
assert.equal(blocked("planner", "bash", { command: "git add ." }), false);

assert.equal(blocked("code_reviewer", "write", { path: "review.md" }), true);
assert.equal(blocked("code_reviewer", "bash", { command: "git diff" }), false);
assert.equal(blocked("code_reviewer", "bash", { command: "npm test" }), true);

assert.equal(blocked("req_analyzer", "write", { path: ".analysis/brief.md" }), false);
assert.equal(blocked("req_analyzer", "bash", { command: "codegraph sync" }), false);
assert.equal(blocked("explorer", "write", { path: ".codegraph/index.json" }), false);
assert.equal(blocked("explorer", "edit", { path: ".analysis/findings.md" }), false);
assert.equal(blocked("explorer", "bash", { command: "codegraph sync" }), false);
assert.equal(blocked("thinker", "write", { path: "x.md" }), true);

assert.equal(blocked("tester", "write", { path: "src/test/FooTest.java" }), false);
assert.equal(blocked("tester", "bash", { command: "mvn test" }), false);
assert.equal(blocked("implementer", "edit", { path: "src/main/Foo.java" }), false);

console.log("OMP agent boundary guard tests passed");
