import assert from "node:assert/strict";
import test from "node:test";

import workflowBootstrapReminder, {
  WORKFLOW_BOOTSTRAP_MESSAGE,
  createBootstrapMessage,
  isTopLevelAgent,
} from "./workflow-bootstrap-reminder.mjs";

test("isTopLevelAgent prefers OMP kind over depth", () => {
  assert.equal(isTopLevelAgent({ kind: "main", depth: 0 }), true);
  assert.equal(isTopLevelAgent({ kind: "sub", depth: 1, parentId: "Main" }), false);
  assert.equal(isTopLevelAgent({ kind: "sub", depth: 0, parentId: "Main" }), false);
});

test("isTopLevelAgent recognizes depth as a compatibility fallback", () => {
  assert.equal(isTopLevelAgent({ depth: 0 }), true);
  assert.equal(isTopLevelAgent({ depth: 1 }), false);
  assert.equal(isTopLevelAgent({ taskDepth: 3 }), false);
});

test("isTopLevelAgent recognizes explicit top-level/subagent flags", () => {
  assert.equal(isTopLevelAgent({ isTopLevel: true }), true);
  assert.equal(isTopLevelAgent({ isTopLevel: false }), false);
  assert.equal(isTopLevelAgent({ isSubagent: false }), true);
  assert.equal(isTopLevelAgent({ isSubagent: true }), false);
});

test("isTopLevelAgent fails closed when identity is unavailable", () => {
  assert.equal(isTopLevelAgent(undefined), false);
  assert.equal(isTopLevelAgent(null), false);
  assert.equal(isTopLevelAgent({}), false);
});

test("isTopLevelAgent can fall back to parent identity", () => {
  assert.equal(isTopLevelAgent({ parentId: null }), true);
  assert.equal(isTopLevelAgent({ parentAgentId: "" }), true);
  assert.equal(isTopLevelAgent({ parentId: "parent-1" }), false);
});

test("bootstrap message points to router and preserves boundaries", () => {
  const message = createBootstrapMessage();

  assert.equal(message.customType, "omp-workflow-bootstrap-reminder");
  assert.equal(message.display, false);
  assert.match(message.content, /\.omp\/WORKFLOW_ROUTER\.md/);
  assert.match(message.content, /DIRECT/);
  assert.match(message.content, /CLARIFICATION/);
  assert.match(message.content, /WORKFLOW/);
  assert.match(message.content, /does not relax project gates/i);
  assert.match(WORKFLOW_BOOTSTRAP_MESSAGE, /does not select a mode/i);
});

test("extension injects once for the first top-level turn", async () => {
  let handler;
  const pi = {
    on(event, registered) {
      assert.equal(event, "before_agent_start");
      handler = registered;
    },
  };

  workflowBootstrapReminder(pi);
  assert.equal(typeof handler, "function");

  const first = await handler(
    { type: "before_agent_start", prompt: "update config" },
    { agent: { taskDepth: 0 } },
  );
  assert.equal(first?.message?.customType, "omp-workflow-bootstrap-reminder");

  const second = await handler(
    { type: "before_agent_start", prompt: "next prompt" },
    { agent: { taskDepth: 0 } },
  );
  assert.equal(second, undefined);
});

test("subagent events do not inject or consume the top-level latch", async () => {
  let handler;
  const pi = {
    on(_event, registered) {
      handler = registered;
    },
  };

  workflowBootstrapReminder(pi);

  const child = await handler(
    { type: "before_agent_start", prompt: "child task" },
    { agent: { taskDepth: 1 } },
  );
  assert.equal(child, undefined);

  const main = await handler(
    { type: "before_agent_start", prompt: "top-level task" },
    { agent: { taskDepth: 0 } },
  );
  assert.equal(main?.message?.customType, "omp-workflow-bootstrap-reminder");
});

test("a new extension runtime gets a fresh latch", async () => {
  const handlers = [];

  for (let i = 0; i < 2; i += 1) {
    let handler;
    workflowBootstrapReminder({
      on(_event, registered) {
        handler = registered;
      },
    });
    handlers.push(handler);
  }

  for (const handler of handlers) {
    const result = await handler(
      { type: "before_agent_start", prompt: "resumed runtime" },
      { agent: { taskDepth: 0 } },
    );
    assert.equal(result?.message?.customType, "omp-workflow-bootstrap-reminder");
  }
});
