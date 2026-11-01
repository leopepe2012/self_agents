const assert = require("node:assert/strict");
const { classifyMcpTool, evaluate, isSafeShellCommand } = require("./enforce-agent-boundaries.js");

assert.equal(isSafeShellCommand("git status --short"), true);
assert.equal(isSafeShellCommand("git diff -- src/main/App.java"), true);
assert.equal(isSafeShellCommand("git -C /repo status --short"), true);
assert.equal(isSafeShellCommand("git --no-pager diff"), true);
assert.equal(isSafeShellCommand("rg --files .agents"), true);
assert.equal(isSafeShellCommand("cat README.md"), true);
assert.equal(isSafeShellCommand("rm -rf build"), false);
assert.equal(isSafeShellCommand("cat README.md > /tmp/x"), false);
assert.equal(isSafeShellCommand("rg TODO | head"), false);
assert.equal(isSafeShellCommand("node script.js"), false);
assert.equal(isSafeShellCommand("git checkout -- file"), false);

assert.equal(classifyMcpTool("mcp__GitHub__fetch_file"), "read_only");
assert.equal(classifyMcpTool("mcp__GitHub__fetch_commit"), "read_only");
assert.equal(classifyMcpTool("mcp__GitHub__fetch"), "read_only");
assert.equal(classifyMcpTool("mcp__Exa__search"), "read_only");
assert.equal(classifyMcpTool("mcp__GitHub__search_issues"), "read_only");
assert.equal(classifyMcpTool("mcp__GitHub__update_file"), "mutating");
assert.equal(classifyMcpTool("mcp__Gmail__send_message"), "mutating");
assert.equal(classifyMcpTool("mcp__Example__get_and_update"), "mutating");
assert.equal(classifyMcpTool("mcp__Example__get_or_create"), "mutating");
assert.equal(classifyMcpTool("mcp__Example__do_thing"), "unknown");

assert.equal(evaluate({ agent_type: "req_analyzer", tool_name: "Write", tool_input: {} }), null);
assert.equal(evaluate({ agent_type: "req_analyzer", tool_name: "Bash", tool_input: { command: "codegraph sync" } }), null);
assert.equal(evaluate({ agent_type: "explorer", tool_name: "Write", tool_input: {} }), null);
assert.equal(evaluate({ agent_type: "explorer", tool_name: "Bash", tool_input: { command: "codegraph sync" } }), null);
assert.match(evaluate({ agent_type: "thinker", tool_name: "Write", tool_input: {} }), /read-only/);
assert.match(evaluate({ agent_type: "uiux_designer", tool_name: "mcp__GitHub__update_issue", tool_input: {} }), /mutating MCP/);
assert.equal(evaluate({ agent_type: "implementer", tool_name: "Write", tool_input: {} }), null);
assert.equal(evaluate({ tool_name: "Write", tool_input: {} }), null); // main thread

assert.equal(evaluate({ agent_type: "worker", tool_name: "Edit", tool_input: {} }), null);
assert.equal(evaluate({ agent_type: "worker", tool_name: "Write", tool_input: {} }), null);
assert.match(evaluate({ agent_type: "worker", tool_name: "mcp__GitHub__update_file", tool_input: {} }), /worker may not/);
assert.match(evaluate({ agent_type: "worker", tool_name: "Bash", tool_input: { command: "git commit -m x" } }), /worker shell/);
assert.match(evaluate({ agent_type: "worker", tool_name: "Bash", tool_input: { command: "git -C . push origin main" } }), /worker shell/);
assert.match(evaluate({ agent_type: "worker", tool_name: "Bash", tool_input: { command: "python -c 'print(1)'" } }), /worker shell/);
assert.match(evaluate({ agent_type: "worker", tool_name: "Bash", tool_input: { command: "rg --pre=evil x ." } }), /worker shell/);
assert.equal(evaluate({ agent_type: "worker", tool_name: "Bash", tool_input: { command: "mvn -q -DskipTests compile" } }), null);
assert.equal(evaluate({ agent_type: "worker", tool_name: "Bash", tool_input: { command: "git diff" } }), null);

console.log("enforce-agent-boundaries: all tests passed");
