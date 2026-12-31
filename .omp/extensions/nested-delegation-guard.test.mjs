import assert from "node:assert/strict";
import test from "node:test";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import crypto from "node:crypto";
import guard, { ENVELOPE_BEGIN, ENVELOPE_END, createNestedLedger, parseNestedEnvelope, validateNestedTask, validateNestedTaskBatch, evaluateNestedExplorerTool, evaluateNestedWorkerTool, validateWorkerAuthorization, nestedChildId, prepareSupportDirectory, reconcileFailedTaskResult } from "./nested-delegation-guard.mjs";
const parent = { kind: "sub", name: "planner", id: "planner-17", depth: 1 };
const root = process.cwd();
function task(name = "nd-a", write = "none") {
  const boundary = write === "none"
    ? { ownership: "workspace_write", write_intent: "none", baseline_required: false, allowed_paths: [] }
    : { ownership: "workspace_write", write_intent: "support_artifacts", baseline_required: true, allowed_paths: [".agents/orchestration/runtime/nested-support/" + name] };
  const e = { protocol: "nested-delegation/v1", delegation_id: name, parent: { id: parent.id, role: parent.name }, child: { role: "explorer" },
    source: { kind: "request", reference: "user request in active dispatch" },
    context: { repository_root: ".", requirements: ["Trace source consumers"], artifact_refs: [] },
    mutation_boundary: boundary, handoff: { context_preflight: true, evidence_refs: true } };
  return { name, agent: "explorer", solutionSpace: "Bounded repository inspection and exact evidence",
    task: ["Assignment", "References", "Scope and constraints", "Completion and verification", "Handoff", ENVELOPE_BEGIN, JSON.stringify(e), ENVELOPE_END].join("\n") };
}
function batch(...items) {
  return {context:"Original user requirement and repository root; independent context gate mandatory.",tasks:items};
}
function harness(cwd = root, extra = {}) {
  const handlers = new Map(); const listeners = new Map();
  guard({ on(name, fn) { handlers.set(name, fn); }, events: { on(name, fn) { listeners.set(name, fn); } } });
  return { dispatch: (name, evt, agent = parent, overrides = {}) =>
    handlers.get(name)(evt, { agent, cwd, ...extra, ...overrides }),
    emit: (evt) => listeners.get("task:subagent:lifecycle")?.(evt) };
}
function startedImplementerFixture(t) {
  const base = fs.mkdtempSync(path.join(os.tmpdir(), "nd-host-"));
  t.after(() => fs.rmSync(base, { recursive: true, force: true }));
  const workflow = "wf-nd";
  const evidenceDir = `.agents/orchestration/runtime/${workflow}-evidence/`;
  const hash = bytes => crypto.createHash("sha256").update(bytes).digest("hex");
  const write = (ref, value) => {
    const raw = JSON.stringify(value) + "\n";
    const target = path.join(base, ref);
    fs.mkdirSync(path.dirname(target), { recursive: true });
    fs.writeFileSync(target, raw);
    return { ref, sha256: hash(raw) };
  };
  const sessionFile = path.join(base, "impl-session.jsonl");
  fs.writeFileSync(sessionFile, "{}\n");
  const sessionSha = crypto.createHash("sha256").update(fs.realpathSync.native(sessionFile)).digest("hex");
  const attemptId = "a".repeat(64);
  const workspace = path.join(base, hash(attemptId));
  fs.mkdirSync(workspace);
  fs.writeFileSync(path.join(workspace, ".git"), "gitdir: fixture\n");
  const workspaceRecord = { attempt_id: attemptId, path: workspace, branch_ref: "refs/heads/knowledge-attempt/x",
    target_ref: "refs/heads/main", base_oid: "1".repeat(40) };
  fs.writeFileSync(path.join(base, hash(attemptId) + ".json"),
    JSON.stringify({ workspace: workspaceRecord }) + "\n");
  const approval = { status: "approved", knowledge_approval_ref: "ref-approval" };
  const plan = write(evidenceDir + "plan.json", {});
  const intent = write(evidenceDir + "intent.json", { approval_ref: "ref-approval" });
  const boundaryValue = { contract: "knowledge-core-boundary/v1", workflow_id: workflow,
    attempt_id: attemptId, dispatch_id: "d1", role: "implementer", state: "IMPLEMENTATION",
    allowed_paths: ["src/x.py"], intent_digest: intent.sha256, entry_sequence: 0,
    approval_snapshot: approval, baseline: write(evidenceDir + "baseline.json", {}) };
  const boundary = write(evidenceDir + "boundary.json", boundaryValue);
  const claim = write(evidenceDir + "claim.json", { workflow_id: workflow, boundary,
    dispatch_id: "d1", intent_digest: intent.sha256 });
  const attempt = write(evidenceDir + "attempt.json", { workflow_id: workflow, attempt_id: attemptId,
    status: "open", boundary, claim, role: "implementer", phase: "IMPLEMENTATION",
    dispatch_id: "d1", allowed_paths: ["src/x.py"], workspace,
    workspace_record: workspaceRecord, approval_ref: "ref-approval" });
  write(evidenceDir + `core-lifecycle-${boundary.sha256}-admitted.json`, {
    contract: "knowledge-core-native-admission/v1", workflow_id: workflow,
    attempt_id: attemptId, boundary, claim, dispatch_id: "d1", role: "implementer", index: 0 });
  write(evidenceDir + `core-lifecycle-${boundary.sha256}-started.json`, {
    contract: "knowledge-core-native-start/v1", child_id: "impl-17",
    session_sha256: sessionSha, admission: { ref: evidenceDir + `core-lifecycle-${boundary.sha256}-admitted.json`,
      sha256: hash(fs.readFileSync(path.join(base, evidenceDir + `core-lifecycle-${boundary.sha256}-admitted.json`))) } });
  write(`.agents/orchestration/runtime/${workflow}.json`, {
    workflow_id: workflow, status: "running", workflow_definition_version: 6,
    current_state: "IMPLEMENTATION", active_agent: "implementer", approval, history: [],
    execution: { project_knowledge: { intent, plan_check: plan,
      outstanding_boundary: boundary, dispatch_claim: claim, attempts: { [attemptId]: attempt } } } });
  return { root: base, extra: { sessionManager: { getSessionFile: () => sessionFile } } };
}
test("actual nested child identity uses the OMP parent prefix", () => {
  assert.equal(nestedChildId(parent.id, "nd-a"), "planner-17.nd-a");
  assert.equal(nestedChildId("Main.Planner-1", "nd-b"), "Main.Planner-1.nd-b");
  assert.equal(nestedChildId(parent.id, "../bad"), null);
});
test("source and identity validation", () => {
  assert.equal(validateNestedTask(task(), parent, root), null);
  assert.equal(parseNestedEnvelope(task().task).delegation_id, "nd-a");
  const bad = task(); bad.name = "other"; assert.match(validateNestedTask(bad, parent, root), /mismatch/);
  const empty = task(); empty.task = empty.task.replace('"artifact_refs":[]', '"artifact_refs":["missing.md"]');
  assert.match(validateNestedTask(empty, parent, root), /artifact reference/);
});
test("atomic admission: two slots, third rejected; terminal frees exactly once", () => {
  const q = createNestedLedger(2); for (const id of ["a","b","c"]) assert.equal(q.authorize(id, { envelope: {}, parentToolCallId: "call-" + id }), true);
  assert.equal(q.admit("a"), true); assert.equal(q.admit("b"), true);
  assert.equal(q.admit("c"), false);
  assert.equal(q.activeCount, 2);
  assert.equal(q.lifecycle({ id: "a", parentToolCallId: "call-a", status: "completed" }), true);
  assert.equal(q.lifecycle({ id: "a", parentToolCallId: "call-a", status: "completed" }), false);
  assert.equal(q.admit("c"), false); // rejected attempt cannot later acquire a freed slot
  assert.equal(q.authorize("d", {envelope:{},parentToolCallId:"call-d"}),true);
  assert.equal(q.admit("d"), true);
  assert.equal(q.activeCount, 2);
});
test("tool guard preserves read-only and scoped support writes", () => {
  assert.equal(evaluateNestedExplorerTool("read", {}, { write_intent: "none" }, root), null);
  assert.match(evaluateNestedExplorerTool("bash", { command: "rm -rf ." }, { write_intent: "none" }, root), /bash/);
  assert.match(evaluateNestedExplorerTool("write", { path: "src/a.ts" }, { write_intent: "none" }, root), /not permitted/);
});
test("pre-spawn denies unvalidated, disallowed, and over-quota requests", async () => {
  const h = harness();
  assert.match((await h.dispatch("before_subagent_spawn", { agent: "explorer", invocationKind: "task", spawnKey: "nd-a" })).reason, /validated/);
  for (const name of ["nd-a", "nd-b", "nd-c"]) assert.equal(h.dispatch("tool_call", { toolName: "task", toolCallId: "call-" + name, input: batch(task(name)) }), undefined);
  for (const name of ["nd-a", "nd-b"]) assert.equal(await h.dispatch("before_subagent_spawn", { agent: "explorer", invocationKind: "task", spawnKey: nestedChildId(parent.id, name) }), undefined);
  assert.match((await h.dispatch("before_subagent_spawn", { agent: "explorer", invocationKind: "task", spawnKey: nestedChildId(parent.id, "nd-c") })).reason, /two active/);
  h.emit({ id: nestedChildId(parent.id, "nd-a"), parentToolCallId: "call-nd-a", status: "failed" });
  assert.match((await h.dispatch("before_subagent_spawn", { agent: "explorer", invocationKind: "task", spawnKey: nestedChildId(parent.id, "nd-c") })).reason,/validated/);
  assert.equal(h.dispatch("tool_call", {toolName:"task",toolCallId:"call-nd-d",input:batch(task("nd-d"))}),undefined);
  assert.equal(await h.dispatch("before_subagent_spawn", { agent: "explorer", invocationKind: "task", spawnKey: nestedChildId(parent.id, "nd-d") }), undefined);
});
test("main tasks unaffected; unapproved nested roles rejected", async () => {
  const h = harness();
  assert.equal(await h.dispatch("before_subagent_spawn", { agent: "implementer", invocationKind: "task", spawnKey: "x" }, {kind:"main",name:"main",id:"Main",depth:0}), undefined);
  assert.match((await h.dispatch("before_subagent_spawn", { agent:"explorer", invocationKind:"task", spawnKey:"x"}, {kind:"sub",name:"tester",id:"t1",depth:1})).reason, /disabled/);
});
test("child cannot mutate without validated prompt and proper boundary", () => {
  const h = harness();
  const child = { kind:"sub", name:"explorer", id:"planner-17.nd-a", parentId:"planner-17", depth:2 };
  assert.match(h.dispatch("tool_call", { toolName:"write",input:{path:"any"} }, child).reason, /no verified/);
  h.dispatch("before_agent_start", {prompt:task().task}, child);
  assert.equal(h.dispatch("tool_call",{toolName:"read",input:{path:"README.md"}},child), undefined);
  assert.match(h.dispatch("tool_call",{toolName:"write",input:{path:"README.md"}},child).reason,/not permitted/);
});

test("support write requires existing baseline reference", () => {
  const t = task("nd-baseline", "support_artifacts");
  assert.match(validateNestedTask(t, parent, root), /baseline evidence/);
});
test("separate session ledgers do not share quota", () => {
  const a = createNestedLedger(2), b = createNestedLedger(2);
  a.authorize("one", { envelope:{},parentToolCallId:"aa" }); a.authorize("two", { envelope:{},parentToolCallId:"ab" }); a.admit("one"); a.admit("two");
  b.authorize("other", { envelope:{},parentToolCallId:"ba" }); assert.equal(b.admit("other"), true);
  assert.equal(a.activeCount, 2); assert.equal(b.activeCount, 1);
});

test("terminal status with mismatched parent tool call cannot release slot", () => {
  const q = createNestedLedger(2);
  q.authorize("nd-a", { envelope:{}, parentToolCallId:"tool-17" });
  assert.equal(q.admit("nd-a"), true);
  assert.equal(q.lifecycle({id:"nd-a",parentToolCallId:"tool-18",status:"completed"}),false);
  assert.equal(q.lifecycle({id:"nd-a",status:"aborted"}),false);
  assert.equal(q.activeCount,1);
  assert.equal(q.lifecycle({id:"nd-a",parentToolCallId:"tool-17",status:"completed"}),true);
  assert.equal(q.activeCount,0);
});

test("revive and completed nested turns cannot reuse previous write/read authority", () => {
  const h = harness(), child = {kind:"sub",name:"explorer",id:"planner-17.nd-a",parentId:"planner-17",depth:2};
  h.dispatch("before_agent_start",{prompt:task().task},child);
  assert.equal(h.dispatch("tool_call",{toolName:"read",input:{}},child),undefined);
  h.dispatch("before_agent_start",{reason:"revive",prompt:""},child);
  assert.match(h.dispatch("tool_call",{toolName:"read",input:{}},child).reason,/no verified/);
  const next = harness();
  next.dispatch("before_agent_start",{prompt:task().task},child);
  next.dispatch("agent_end",{},child);
  next.dispatch("before_agent_start",{prompt:task().task},child);
  assert.match(next.dispatch("tool_call",{toolName:"read",input:{}},child).reason,/no verified/);
});

test("parent receives true runtime identity before composing task prompt", () => {
  const h = harness();
  const r = h.dispatch("before_agent_start",{reason:"prompt",prompt:"Plan a change"},parent);
  assert.equal(r.message.customType,"omp-nested-delegation-identity");
  assert.match(r.message.content,/planner-17/);
  assert.match(r.message.content,/planner/);
});

test("native OMP built-in tool lists must not be passed as task.tools", () => {
  const item = task();
  assert.equal(Object.hasOwn(item, "tools"), false);
  assert.equal(validateNestedTask(item, parent, root), null);
  item.tools = ["read", "grep", "glob", "bash", "yield"];
  assert.match(validateNestedTask(item, parent, root), /eval-kernel tools/);
  const h = harness();
  assert.match(h.dispatch("tool_call", { toolName: "task", toolCallId: "call-eval-bug", input: batch(item) }).reason, /omit task\.tools/);
  item.tools = [];
  assert.match(validateNestedTask(item, parent, root), /omit task\.tools/);
});
test("built-in read access is specified in OMP agent profiles, not task invocation", () => {
  for (const role of ["explorer", "worker"]) {
    const profile = fs.readFileSync(path.join(root, ".omp", "agents", role + ".md"), "utf8");
    assert.match(profile, /\ntools:\s*\n\s+- read\s*\n/);
    assert.match(profile, /\nspawns: \[\]/);
  }
});

test("pre-spawn rejects an unprefixed or collision-renamed OMP id", async () => {
  const h = harness();
  assert.equal(h.dispatch("tool_call", { toolName: "task", toolCallId: "call-a", input: batch(task("nd-a")) }), undefined);
  assert.match((await h.dispatch("before_subagent_spawn", { agent: "explorer", invocationKind: "task", spawnKey: "nd-a" })).reason, /validated/);
  assert.match((await h.dispatch("before_subagent_spawn", { agent: "explorer", invocationKind: "task", spawnKey: "planner-17.nd-a-2" })).reason, /validated/);
  assert.equal(await h.dispatch("before_subagent_spawn", { agent: "explorer", invocationKind: "task", spawnKey: "planner-17.nd-a" }), undefined);
});

test("support path preparation refuses symlink ancestors without writing outside project", (t) => {
  const parentDir = fs.mkdtempSync(path.join(os.tmpdir(), "nd-symlink-"));
  const workspace = path.join(parentDir, "repo");
  const external = path.join(parentDir, "outside");
  fs.mkdirSync(workspace);
  fs.mkdirSync(external);
  const allowed = ".agents/orchestration/runtime/nested-support/nd-link";
  try {
    try { fs.symlinkSync(external, path.join(workspace, ".agents"), "dir"); }
    catch (err) {
      if (["EPERM", "EACCES", "ENOTSUP"].includes(err.code)) { t.skip("symlink requires platform privileges"); return; }
      throw err;
    }
    assert.equal(prepareSupportDirectory(workspace, allowed), false);
    assert.equal(fs.readdirSync(external).length, 0);
  } finally { fs.rmSync(parentDir, { recursive:true, force:true }); }
});
test("support root and file-level symlinks are rejected while plain support writes pass", (t) => {
  const base = fs.mkdtempSync(path.join(os.tmpdir(), "nd-path-"));
  const workspace = path.join(base, "repo");
  const external = path.join(base, "outside");
  const allowed = ".agents/orchestration/runtime/nested-support/nd-path";
  fs.mkdirSync(workspace);
  fs.mkdirSync(external);
  try {
    assert.equal(prepareSupportDirectory(workspace, allowed), true);
    const dest = allowed + "/result.md";
    const boundary = {write_intent:"support_artifacts",allowed_paths:[allowed]};
    assert.equal(evaluateNestedExplorerTool("write", {path:dest},boundary,workspace), null);
    fs.writeFileSync(path.join(workspace, dest), "ok");
    assert.equal(evaluateNestedExplorerTool("edit", {path:dest},boundary,workspace), null);
    const externalFile = path.join(external,"result.md");
    fs.writeFileSync(externalFile,"external");
    try { fs.symlinkSync(externalFile, path.join(workspace, allowed, "link.md"), "file"); }
    catch(err) { if (["EPERM","EACCES","ENOTSUP"].includes(err.code)) {t.skip("symlink requires platform privileges");return;} throw err; }
    assert.match(evaluateNestedExplorerTool("write",{path:allowed+"/link.md"},boundary,workspace),/outside assigned/);
    const nested = path.join(workspace,allowed,"nested");
    fs.mkdirSync(nested);
    fs.symlinkSync(external, path.join(nested, "alias"), "dir");
    assert.match(evaluateNestedExplorerTool("write",{path:allowed+"/nested/alias/escape.md"},boundary,workspace),/outside assigned/);
    assert.equal(fs.readFileSync(externalFile,"utf8"),"external");
  } finally {fs.rmSync(base,{recursive:true,force:true});}
});
test("pre-spawn refuses symlinked support directory", (t) => {
  const base = fs.mkdtempSync(path.join(os.tmpdir(), "nd-prep-"));
  const workspace = path.join(base,"repo");
  const external = path.join(base,"outside");
  fs.mkdirSync(workspace); fs.mkdirSync(external);
  try {
    const allowed = ".agents/orchestration/runtime/nested-support/nd-write";
    const parentFolder = path.join(workspace,".agents","orchestration","runtime");
    fs.mkdirSync(parentFolder,{recursive:true});
    try { fs.symlinkSync(external,path.join(parentFolder,"nested-support"),"dir"); }
    catch (err) {
      if (["EPERM", "EACCES", "ENOTSUP"].includes(err.code)) { t.skip("symlink requires platform privileges"); return; }
      throw err;
    }
    assert.equal(prepareSupportDirectory(workspace,allowed),false);
    assert.equal(fs.readdirSync(external).length,0);
  } finally {fs.rmSync(base,{recursive:true,force:true});}
});

test("pre-launch task failure frees reserved slot and allows another spawn", () => {
  const q = createNestedLedger(2);
  for (const n of ["a","b","c"]) q.authorize("planner-17." + n,{envelope:{},parentToolCallId:"call-" + n});
  assert.equal(q.admit("planner-17.a"),true);
  assert.equal(q.admit("planner-17.b"),true);
  assert.equal(q.admit("planner-17.c"),false);
  assert.equal(reconcileFailedTaskResult(q,{
    toolName:"task",toolCallId:"call-a",isError:true,
    content:[{type:"text",text:"Task execution failed: could not create subagent session"}],
    details:{results:[]}
  }),1);
  assert.equal(q.admit("planner-17.c"),false);
  q.authorize("planner-17.d",{envelope:{},parentToolCallId:"call-d"});
  assert.equal(q.admit("planner-17.d"),true);
  assert.equal(q.activeCount,2);
});
test("unknown failures, running async jobs, unrelated calls and active children never free a slot", () => {
  const q=createNestedLedger(2);
  q.authorize("planner-17.a",{envelope:{},parentToolCallId:"task-17"});
  q.authorize("planner-17.b",{envelope:{},parentToolCallId:"task-17"});
  q.admit("planner-17.a");
  q.admit("planner-17.b");
  assert.equal(q.lifecycle({id:"planner-17.a",parentToolCallId:"task-17",status:"started"}),true);
  const result=(overrides)=>({toolName:"task",toolCallId:"task-17",isError:true,content:[{type:"text",text:"Task execution failed: failed"}],details:{results:[]},...overrides});
  assert.equal(reconcileFailedTaskResult(q,result({toolCallId:"another"})),0);
  assert.equal(reconcileFailedTaskResult(q,result({details:{results:[],async:{state:"running"}}})),0);
  assert.equal(reconcileFailedTaskResult(q,result({content:[{type:"text",text:"Unknown error"}]})),0);
  assert.equal(q.activeCount,2);
  assert.equal(reconcileFailedTaskResult(q,result({})),1);
  assert.equal(q.activeCount,1);
  assert.equal(reconcileFailedTaskResult(q,result({})),0);
});
test("batch failure reconciles only failed exact child ids", () => {
  const q=createNestedLedger(2);
  for (const n of ["a","b"]) {q.authorize("planner-17."+n,{envelope:{},parentToolCallId:"batch-call"});q.admit("planner-17."+n);}
  assert.equal(reconcileFailedTaskResult(q,{toolName:"task",toolCallId:"batch-call",
    isError:true,details:{results:[{id:"planner-17.a",exitCode:1,error:"preflight"}]},
    content:[{type:"text",text:"Failure"}]}),1);
  assert.equal(q.slots.has("planner-17.a"),false);
  assert.equal(q.slots.has("planner-17.b"),true);
});
test("parent tool_result listener reconciles a failed pre-launch reservation", async () => {
  const h=harness();
  for (const n of ["a","b","c"]) {
    const item=task(n);
    assert.equal(h.dispatch("tool_call",{toolName:"task",toolCallId:"call-"+n,input:batch(item)}),undefined);
  }
  for (const n of ["a","b"]) assert.equal(await h.dispatch("before_subagent_spawn",{agent:"explorer",invocationKind:"task",spawnKey:nestedChildId(parent.id,n)}),undefined);
  assert.match((await h.dispatch("before_subagent_spawn",{agent:"explorer",invocationKind:"task",spawnKey:nestedChildId(parent.id,"c")})).reason,/two active/);
  h.dispatch("tool_result",{toolName:"task",toolCallId:"call-a",isError:true,
    content:[{type:"text",text:"Task execution failed: init error"}],details:{results:[]}});
  assert.match((await h.dispatch("before_subagent_spawn",{agent:"explorer",invocationKind:"task",spawnKey:nestedChildId(parent.id,"c")})).reason,/validated/);
  assert.equal(h.dispatch("tool_call",{toolName:"task",toolCallId:"call-d",input:batch(task("d"))}),undefined);
  assert.equal(await h.dispatch("before_subagent_spawn",{agent:"explorer",invocationKind:"task",spawnKey:nestedChildId(parent.id,"d")}),undefined);
});

test("failed native preflight revokes only matching unconsumed authorization", () => {
  const q=createNestedLedger(2);
  q.authorize("planner-17.a",{envelope:{},parentToolCallId:"call-a"});
  q.authorize("planner-17.b",{envelope:{},parentToolCallId:"call-b"});
  assert.equal(reconcileFailedTaskResult(q,{
    toolName:"task",toolCallId:"call-a",isError:true,
    content:[{type:"text",text:"Task execution failed: native preflight error"}],details:{results:[]}
  }),0);
  assert.equal(q.authorized.has("planner-17.a"),false);
  assert.equal(q.authorized.has("planner-17.b"),true);
});

const implementer = {kind:"sub",id:"impl-17",name:"implementer",depth:1};
function nestedTaskFor(parent, role, name = "n-child", intent = "none") {
  const item = task(name);
  item.solutionSpace = "Gather bounded evidence or make the already approved mechanical edit";
  const e = parseNestedEnvelope(item.task);
  e.parent = {id:parent.id,role:parent.name};
  e.child.role = role;
  if (role === "worker") {
    item.agent = "worker";
    e.mutation_boundary = intent === "none"
      ? {ownership:"read_only",write_intent:"none",baseline_required:false,allowed_paths:[]}
      : {ownership:"approved_production",write_intent:"production",baseline_required:true,
         approved_scope_ref:"plan/implementation.md", workspace_baseline_ref:"evidence/baseline.json",
         allowed_paths:["src/x.py"],operation:"update",expected_change:"change one value"};
    if (intent === "production") {
      e.runtime_state_ref=".agents/orchestration/runtime/wf-1.json";
      e.worker_dispatch_ref=".agents/orchestration/runtime/dispatch/worker-1.json";
    }
  }
  item.task=["Assignment","References","Scope and constraints",
    "Completion and verification","Handoff",ENVELOPE_BEGIN,JSON.stringify(e),ENVELOPE_END].join("\n");
  return item;
}
test("implementer can spawn explorer and read-only worker with one shared two-slot budget",async(t)=>{
  const host=startedImplementerFixture(t), h=harness(host.root,host.extra);
  const ex=nestedTaskFor(implementer,"explorer","impl-explore");
  const wk=nestedTaskFor(implementer,"worker","impl-worker");
  const extra=nestedTaskFor(implementer,"explorer","impl-extra");
  for (const [item,call] of [[ex,"call-x"],[wk,"call-w"],[extra,"call-e"]]) {
    assert.equal(validateNestedTask(item,implementer,host.root),null);
    assert.equal(h.dispatch("tool_call",{toolName:"task",toolCallId:call,input:batch(item)},implementer),undefined);
  }
  assert.equal(await h.dispatch("before_subagent_spawn",{agent:"explorer",spawnKey:nestedChildId(implementer.id,"impl-explore"),invocationKind:"task"},implementer),undefined);
  assert.equal(await h.dispatch("before_subagent_spawn",{agent:"worker",spawnKey:nestedChildId(implementer.id,"impl-worker"),invocationKind:"task"},implementer),undefined);
  assert.match((await h.dispatch("before_subagent_spawn",{agent:"explorer",spawnKey:nestedChildId(implementer.id,"impl-extra"),invocationKind:"task"},implementer)).reason,/two active/);
  h.emit({id:nestedChildId(implementer.id,"impl-worker"),parentToolCallId:"call-w",status:"completed"});
  const after=nestedTaskFor(implementer,"worker","impl-next");
  assert.equal(h.dispatch("tool_call",{toolName:"task",toolCallId:"call-next",input:batch(after)},implementer),undefined);
  assert.equal(await h.dispatch("before_subagent_spawn",{agent:"worker",spawnKey:nestedChildId(implementer.id,"impl-next"),invocationKind:"task"},implementer),undefined);
});
test("implementer child role mismatch denied before spawn and reviewer cannot spawn worker",async(t)=>{
  const host=startedImplementerFixture(t), h=harness(host.root,host.extra),worker=nestedTaskFor(implementer,"worker","impl-check");
  assert.equal(h.dispatch("tool_call",{toolName:"task",toolCallId:"call-a",input:batch(worker)},implementer),undefined);
  assert.match((await h.dispatch("before_subagent_spawn",{agent:"explorer",spawnKey:nestedChildId(implementer.id,"impl-check"),invocationKind:"task"},implementer)).reason,/role differs/);
  assert.match(validateNestedTask(nestedTaskFor(parent,"worker","bad"),parent,root),/role pair denied/);
  assert.match((await h.dispatch("before_subagent_spawn",{agent:"worker",spawnKey:"planner-17.bad",invocationKind:"task"},parent)).reason,/role not allowed/);
});
test("read-only nested worker independently reads context and rejects writes/unsafe shell",()=>{
  const h=harness(), child={kind:"sub",id:"impl-17.impl-worker",name:"worker",parentId:"impl-17",depth:2};
  assert.match(h.dispatch("tool_call",{toolName:"read",input:{}},child).reason,/no verified/);
  h.dispatch("before_agent_start",{prompt:nestedTaskFor(implementer,"worker","impl-worker").task},child);
  assert.equal(h.dispatch("tool_call",{toolName:"read",input:{}},child),undefined);
  assert.match(h.dispatch("tool_call",{toolName:"edit",input:{path:"src/x.py"}},child).reason,/not allowed/);
  assert.match(h.dispatch("tool_call",{toolName:"bash",input:{command:"rm -rf src"}},child).reason,/restricted/);
});
test("nested worker production requires actual current orchestrator approval and exact paths",()=>{
  const base=fs.mkdtempSync(path.join(os.tmpdir(),"nd-worker-"));
  const mkdir=p=>fs.mkdirSync(path.join(base,p),{recursive:true});
  const write=(p,c)=>{mkdir(path.dirname(p));fs.writeFileSync(path.join(base,p),typeof c==="string"?c:JSON.stringify(c));};
  const runtimeRef=".agents/orchestration/runtime/wf-1.json";
  const dispatchRef=".agents/orchestration/runtime/dispatch/worker-1.json";
  const ref={spec:"plan/spec.md",implementation_plan:"plan/implementation.md",tasks:"plan/tasks.md",verification_plan:"plan/verification.md"};
  try {
    for(const [name,filepath] of Object.entries(ref)) write(filepath,{spec:"REQ-001",implementation_plan:"REQ-001",tasks:"TASK-001 REQ-001",verification_plan:"VP-001 REQ-001"}[name]);
    write("evidence/baseline.json",'{"before":"baseline"}');
    write("src/x.py","value = 1\n");
    mkdir(".agents/scripts");
    fs.copyFileSync(path.join(root,".agents/scripts/validate_subagent_dispatch.py"),path.join(base,".agents/scripts/validate_subagent_dispatch.py"));
    const runtime={workflow_id:"wf-1",workflow_name:"wf_feature_development",current_state:"IMPLEMENTATION",active_agent:"implementer",status:"running",artifacts:ref,approval:{status:"approved",approved_scope:["src/x.py"]}};
    const dispatch={workflow_id:"wf-1",workflow_name:"wf_feature_development",current_state:"IMPLEMENTATION",agent:"worker",delegated_owner:"implementer",
      execution_mode:"delegated_production",artifacts:ref,assignments:{requirement_ids:["REQ-001"],task_ids:["TASK-001"]},
      worker_scope:{operation:"update",allowed_paths:["src/x.py"],expected_change:"change one value"},
      mutation_boundary:{ownership:"approved_production",write_intent:"production",baseline_required:true,approved_scope_ref:"plan/implementation.md",workspace_baseline_ref:"evidence/baseline.json"}};
    write(runtimeRef,runtime);write(dispatchRef,dispatch);
    const worker=nestedTaskFor(implementer,"worker","impl-prod","production");
    const envelope=parseNestedEnvelope(worker.task);
    assert.equal(validateWorkerAuthorization(base,envelope),true);
    assert.equal(validateNestedTask(worker,implementer,base),null);
    const workspace=path.join(base,"workspace");
    fs.mkdirSync(path.join(workspace,"src"),{recursive:true});
    fs.writeFileSync(path.join(workspace,"src/x.py"),"value = 1\n");
    assert.equal(evaluateNestedWorkerTool("edit",{path:"src/x.py"},envelope.mutation_boundary,base,envelope,workspace),null);
    assert.match(evaluateNestedWorkerTool("write",{path:"src/outside.py"},envelope.mutation_boundary,base,envelope,workspace),/outside exact approved/);
    assert.match(evaluateNestedWorkerTool("bash",{command:"rm -rf src"},envelope.mutation_boundary,base,envelope,workspace),/narrow compile/);
    runtime.approval.status="pending";write(runtimeRef,runtime);
    assert.match(evaluateNestedWorkerTool("write",{path:"src/x.py"},envelope.mutation_boundary,base,envelope,workspace),/approval|scope changed/);
  } finally {fs.rmSync(base,{recursive:true,force:true});}
});
test("production worker rejects unsupported evidence, missing authorization, and unapproved scope",()=>{
  const t=nestedTaskFor(implementer,"worker","bad-prod","production");
  assert.match(validateNestedTask(t,implementer,root),/existing workflow dispatch/);
  const erroneous=nestedTaskFor(implementer,"worker","bad-eval-tools");
  erroneous.tools=["read","edit","write"];
  assert.match(validateNestedTask(erroneous,implementer,root),/omit task\.tools/);
});

test("task.batch wraps even one nested child with shared context",async()=>{
  const item=task("batch_one"),params=batch(item),h=harness();
  assert.equal(validateNestedTaskBatch(params),null);
  assert.equal(validateNestedTask(item,parent,root),null);
  assert.equal(h.dispatch("tool_call",{toolName:"task",toolCallId:"batch-1",input:params}),undefined);
  assert.equal(await h.dispatch("before_subagent_spawn",{agent:"explorer",invocationKind:"task",spawnKey:nestedChildId(parent.id,item.name)}),undefined);
});
test("missing tasks, missing context and legacy flat nested calls fail before native task parser",()=>{
  const item=task("flat"),h=harness();
  const cases=[
    [item,/missing tasks/],
    [{context:"only context"},/missing tasks/],
    [{context:"valid",tasks:[]},/missing tasks/],
    [{tasks:[item]},/shared context/],
    [{context:" ",tasks:[item]},/shared context/],
    [{context:"valid",tasks:[item],agent:"explorer"},/invalid batch shape/],
    [{context:"valid",tasks:[item],task:"legacy"},/invalid batch shape/]
  ];
  for(const [input,expected] of cases){
    assert.match(validateNestedTaskBatch(input),expected);
    assert.match(h.dispatch("tool_call",{toolName:"task",toolCallId:"invalid-shape",input}).reason,expected);
  }
});
test("batch supports multiple children with a shared quota of two",async()=>{
  const h=harness(),items=[task("batch_a"),task("batch_b"),task("batch_c")];
  assert.equal(h.dispatch("tool_call",{toolName:"task",toolCallId:"batch-3",input:batch(...items)}),undefined);
  for(const item of items.slice(0,2)){
    assert.equal(await h.dispatch("before_subagent_spawn",{agent:"explorer",invocationKind:"task",spawnKey:nestedChildId(parent.id,item.name)}),undefined);
  }
  assert.match((await h.dispatch("before_subagent_spawn",{agent:"explorer",invocationKind:"task",spawnKey:nestedChildId(parent.id,items[2].name)})).reason,/two active/);
});
test("batch item requires solutionSpace and still denies task.tools",()=>{
  const h=harness(),missing=task("missing_space");delete missing.solutionSpace;
  assert.match(validateNestedTask(missing,parent,root),/solutionSpace/);
  assert.match(h.dispatch("tool_call",{toolName:"task",toolCallId:"call-missing",input:batch(missing)}).reason,/solutionSpace/);
  const unknown=task("bad_tools");unknown.tools=["read","grep","bash"];
  assert.match(h.dispatch("tool_call",{toolName:"task",toolCallId:"call-unknown",input:batch(unknown)}).reason,/omit task\.tools/);
});

const SUPPORT_ROOT = ".agents/orchestration/runtime/nested-support";
function supportFixture(t, { managed = false } = {}) {
  if (managed) {
    const host = startedImplementerFixture(t);
    return { root: host.root, extra: host.extra, parentAgent: implementer,
      baselineRef: ".agents/orchestration/runtime/wf-nd-evidence/baseline.json" };
  }
  const base = fs.realpathSync.native(fs.mkdtempSync(path.join(os.tmpdir(), "nd-support-")));
  t.after(() => fs.rmSync(base, { recursive: true, force: true }));
  const baselineRef = "evidence/baseline.json";
  fs.mkdirSync(path.join(base, "evidence"), { recursive: true });
  fs.writeFileSync(path.join(base, baselineRef), JSON.stringify({ baseline: true }) + "\n");
  return { root: base, extra: {}, parentAgent: parent, baselineRef };
}
function supportTask({ parentAgent = parent, name = "nd-support", baselineRef, sourceKind = "request" }) {
  const boundary = { ownership: "workspace_write", write_intent: "support_artifacts", baseline_required: true,
    allowed_paths: [SUPPORT_ROOT + "/" + name], workspace_baseline_ref: baselineRef };
  const envelope = { protocol: "nested-delegation/v1", delegation_id: name,
    parent: { id: parentAgent.id, role: parentAgent.name }, child: { role: "explorer" },
    source: { kind: sourceKind, reference: "nested support allocation" },
    context: { repository_root: ".", requirements: ["Collect bounded support evidence"], artifact_refs: [] },
    mutation_boundary: boundary, handoff: { context_preflight: true, evidence_refs: true } };
  return { name, agent: "explorer", solutionSpace: "Bounded repository inspection and exact evidence",
    task: ["Assignment", "References", "Scope and constraints", "Completion and verification", "Handoff",
      ENVELOPE_BEGIN, JSON.stringify(envelope), ENVELOPE_END].join("\n") };
}
async function allocateSupport(h, fx, name, { sourceKind = "request" } = {}) {
  const item = supportTask({ parentAgent: fx.parentAgent, name, baselineRef: fx.baselineRef, sourceKind });
  const callId = "call-" + name;
  assert.equal(h.dispatch("tool_call", { toolName: "task", toolCallId: callId, input: batch(item) }, fx.parentAgent), undefined);
  const spawn = await h.dispatch("before_subagent_spawn", { agent: "explorer", invocationKind: "task",
    spawnKey: nestedChildId(fx.parentAgent.id, name), parentToolCallId: callId, itemIndex: 0 }, fx.parentAgent);
  assert.equal(spawn, undefined, JSON.stringify(spawn));
  return { item, callId, id: nestedChildId(fx.parentAgent.id, name),
    dir: path.join(fx.root, SUPPORT_ROOT, name),
    recordFile: path.join(fx.root, SUPPORT_ROOT, name + ".delegation.json") };
}
const readSupportRecord = file => JSON.parse(fs.readFileSync(file, "utf8"));

test("CR-012: nested support record is persisted before directory exposure", async (t) => {
  const fx = supportFixture(t);
  const h = harness(fx.root, fx.extra);
  const item = supportTask({ parentAgent: fx.parentAgent, name: "nd-order", baselineRef: fx.baselineRef });
  const callId = "call-nd-order";
  assert.equal(h.dispatch("tool_call", { toolName: "task", toolCallId: callId, input: batch(item) }, fx.parentAgent), undefined);
  const dir = path.join(fx.root, SUPPORT_ROOT, "nd-order");
  const recordFile = path.join(fx.root, SUPPORT_ROOT, "nd-order.delegation.json");
  const originalMkdir = fs.mkdirSync;
  const observations = [];
  fs.mkdirSync = function (target, ...rest) {
    if (path.resolve(String(target)) === path.resolve(dir)) {
      observations.push({ dirExisted: fs.existsSync(dir),
        record: fs.existsSync(recordFile) ? readSupportRecord(recordFile) : null });
    }
    return originalMkdir.call(fs, target, ...rest);
  };
  try {
    assert.equal(await h.dispatch("before_subagent_spawn", { agent: "explorer", invocationKind: "task",
      spawnKey: nestedChildId(fx.parentAgent.id, "nd-order"), parentToolCallId: callId, itemIndex: 0 }, fx.parentAgent), undefined);
  } finally { fs.mkdirSync = originalMkdir; }
  assert.equal(observations.length, 1);
  assert.equal(observations[0].dirExisted, false);
  assert.equal(observations[0].record?.delegation_id, "nd-order");
  assert.equal(observations[0].record?.status, "active");
  assert.equal(observations[0].record?.finished_at, null);
  assert.equal(readSupportRecord(recordFile).status, "active");
  assert.equal(fs.existsSync(dir), true);
});

test("CR-012: record persistence failure refuses before creating the support directory", async (t) => {
  const fx = supportFixture(t);
  const h = harness(fx.root, fx.extra);
  const item = supportTask({ parentAgent: fx.parentAgent, name: "nd-norecord", baselineRef: fx.baselineRef });
  const callId = "call-nd-norecord";
  assert.equal(h.dispatch("tool_call", { toolName: "task", toolCallId: callId, input: batch(item) }, fx.parentAgent), undefined);
  const dir = path.join(fx.root, SUPPORT_ROOT, "nd-norecord");
  const recordFile = path.join(fx.root, SUPPORT_ROOT, "nd-norecord.delegation.json");
  const originalWrite = fs.writeFileSync;
  fs.writeFileSync = function (target, ...rest) {
    if (path.resolve(String(target)) === path.resolve(recordFile)) {
      const error = new Error("simulated record persistence failure");
      error.code = "EACCES";
      throw error;
    }
    return originalWrite.call(fs, target, ...rest);
  };
  let refused;
  try {
    refused = await h.dispatch("before_subagent_spawn", { agent: "explorer", invocationKind: "task",
      spawnKey: nestedChildId(fx.parentAgent.id, "nd-norecord"), parentToolCallId: callId, itemIndex: 0 }, fx.parentAgent);
  } finally { fs.writeFileSync = originalWrite; }
  assert.equal(refused?.block, true, JSON.stringify(refused));
  assert.match(refused.reason, /cannot prepare isolated support directory/);
  assert.equal(fs.existsSync(dir), false);
  assert.equal(fs.existsSync(recordFile), false);
  // The refused allocation released its slot for another support child.
  const next = await allocateSupport(h, fx, "nd-after-failure");
  assert.equal(fs.existsSync(next.dir), true);
});

test("CR-012: nested child cannot write the sibling delegation record", async (t) => {
  const fx = supportFixture(t);
  const h = harness(fx.root, fx.extra);
  const alloc = await allocateSupport(h, fx, "nd-record");
  const recordBytes = fs.readFileSync(alloc.recordFile, "utf8");
  const boundary = parseNestedEnvelope(alloc.item.task).mutation_boundary;
  for (const record of [SUPPORT_ROOT + "/nd-record.delegation.json", SUPPORT_ROOT + "/nd-record.delegation.json.tmp"]) {
    assert.match(evaluateNestedExplorerTool("write", { path: record }, boundary, fx.root), /outside assigned support directory/);
    assert.match(evaluateNestedExplorerTool("edit", { path: record }, boundary, fx.root), /outside assigned support directory/);
  }
  const child = { kind: "sub", name: "explorer", id: alloc.id, parentId: fx.parentAgent.id, depth: 2 };
  h.dispatch("before_agent_start", { prompt: alloc.item.task }, child);
  assert.equal(h.dispatch("tool_call", { toolName: "write",
    input: { path: SUPPORT_ROOT + "/nd-record/result.md", content: "ok\n" } }, child), undefined);
  for (const record of [SUPPORT_ROOT + "/nd-record.delegation.json", SUPPORT_ROOT + "/nd-record.delegation.json.tmp"]) {
    const denied = h.dispatch("tool_call", { toolName: "write", input: { path: record, content: "{}" } }, child);
    assert.equal(denied?.block, true, JSON.stringify(denied));
    assert.match(denied.reason, /outside assigned support directory|host-owned/);
  }
  assert.equal(fs.readFileSync(alloc.recordFile, "utf8"), recordBytes);
});

test("CR-012: terminal, failed task, pre-start veto and shutdown finish records and keep non-empty outputs", async (t) => {
  const fx = supportFixture(t);
  // Terminal lifecycle event removes an empty support directory.
  {
    const h = harness(fx.root, fx.extra);
    const a = await allocateSupport(h, fx, "nd-terminal");
    assert.equal(readSupportRecord(a.recordFile).status, "active");
    await h.emit({ id: a.id, parentToolCallId: a.callId, status: "completed" });
    const record = readSupportRecord(a.recordFile);
    assert.equal(record.status, "finished");
    assert.ok(record.finished_at);
    assert.equal(fs.existsSync(a.dir), false);
    assert.equal(fs.existsSync(a.recordFile), true);
  }
  // Whole-task failure without a lifecycle terminal.
  {
    const h = harness(fx.root, fx.extra);
    const a = await allocateSupport(h, fx, "nd-taskfail");
    h.dispatch("tool_result", { toolName: "task", toolCallId: a.callId, isError: true,
      content: [{ type: "text", text: "Task execution failed: child failed" }], details: { results: [] } }, fx.parentAgent);
    const record = readSupportRecord(a.recordFile);
    assert.equal(record.status, "finished");
    assert.ok(record.finished_at);
    assert.equal(fs.existsSync(a.dir), false);
  }
  // Per-item failed result without a lifecycle terminal.
  {
    const h = harness(fx.root, fx.extra);
    const a = await allocateSupport(h, fx, "nd-itemfail");
    h.dispatch("tool_result", { toolName: "task", toolCallId: a.callId, isError: false,
      details: { results: [{ id: a.id, index: 0, status: "failed", error: "item failed" }] } }, fx.parentAgent);
    const record = readSupportRecord(a.recordFile);
    assert.equal(record.status, "finished");
    assert.ok(record.finished_at);
    assert.equal(fs.existsSync(a.dir), false);
  }
  // Pre-start veto: reserved slot never started, task reported failed.
  {
    const h = harness(fx.root, fx.extra);
    const a = await allocateSupport(h, fx, "nd-veto");
    h.dispatch("tool_result", { toolName: "task", toolCallId: a.callId, isError: true,
      content: [{ type: "text", text: "Failed to start background task jobs: vetoed" }], details: { results: [] } }, fx.parentAgent);
    const record = readSupportRecord(a.recordFile);
    assert.equal(record.status, "finished");
    assert.ok(record.finished_at);
    assert.equal(fs.existsSync(a.dir), false);
  }
  // Started child failure: active slot has no lifecycle terminal, only a failed task result.
  {
    const h = harness(fx.root, fx.extra);
    const a = await allocateSupport(h, fx, "nd-started-fail");
    await h.emit({ id: a.id, parentToolCallId: a.callId, status: "started" });
    assert.equal(readSupportRecord(a.recordFile).status, "active");
    h.dispatch("tool_result", { toolName: "task", toolCallId: a.callId, isError: true,
      content: [{ type: "text", text: "Task execution failed: active child failed" }], details: { results: [] } }, fx.parentAgent);
    const record = readSupportRecord(a.recordFile);
    assert.equal(record.status, "finished");
    assert.ok(record.finished_at);
    assert.equal(fs.existsSync(a.dir), false);
  }
  // Session shutdown finishes active support allocations.
  {
    const h = harness(fx.root, fx.extra);
    const a = await allocateSupport(h, fx, "nd-shutdown");
    h.dispatch("session_shutdown", {}, fx.parentAgent);
    const record = readSupportRecord(a.recordFile);
    assert.equal(record.status, "finished");
    assert.ok(record.finished_at);
    assert.equal(fs.existsSync(a.dir), false);
  }
  // Non-empty output directory is retained after the record is finished.
  {
    const h = harness(fx.root, fx.extra);
    const a = await allocateSupport(h, fx, "nd-outputs");
    const output = path.join(a.dir, "result.md");
    fs.writeFileSync(output, "kept\n");
    await h.emit({ id: a.id, parentToolCallId: a.callId, status: "failed" });
    const record = readSupportRecord(a.recordFile);
    assert.equal(record.status, "finished");
    assert.ok(record.finished_at);
    assert.equal(fs.existsSync(a.dir), true);
    assert.equal(fs.readFileSync(output, "utf8"), "kept\n");
  }
});

test("CR-012: managed and unmanaged parent identities are recorded without prompt trust", async (t) => {
  const standalone = supportFixture(t);
  for (const [name, kind, expectedKind] of [["nd-request", "request", "request"], ["nd-review", "review", "review"]]) {
    const h = harness(standalone.root, standalone.extra);
    const a = await allocateSupport(h, standalone, name, { sourceKind: kind });
    const record = readSupportRecord(a.recordFile);
    assert.equal(record.parent_kind, expectedKind);
    assert.equal(record.workflow_id, null);
    assert.equal(record.attempt_id, null);
    assert.equal(record.parent_id, standalone.parentAgent.id);
    assert.equal(record.child_id, a.id);
    assert.equal(record.status, "active");
    assert.equal(record.host.pid, process.pid);
    assert.match(record.host.start_utc_ticks, /^\d+$/);
    assert.ok(record.host.domain?.provider);
    await h.emit({ id: a.id, parentToolCallId: a.callId, status: "completed" });
  }
  // A standalone parent cannot claim a workflow source before any allocation.
  {
    const h = harness(standalone.root, standalone.extra);
    const item = supportTask({ parentAgent: standalone.parentAgent, name: "nd-standalone-workflow",
      baselineRef: standalone.baselineRef, sourceKind: "workflow" });
    const callId = "call-nd-standalone-workflow";
    assert.equal(h.dispatch("tool_call", { toolName: "task", toolCallId: callId, input: batch(item) }, standalone.parentAgent), undefined);
    const refused = await h.dispatch("before_subagent_spawn", { agent: "explorer", invocationKind: "task",
      spawnKey: nestedChildId(standalone.parentAgent.id, "nd-standalone-workflow"),
      parentToolCallId: callId, itemIndex: 0 }, standalone.parentAgent);
    assert.equal(refused?.block, true, JSON.stringify(refused));
    assert.match(refused.reason, /no authenticated workflow parent/);
    assert.equal(fs.existsSync(path.join(standalone.root, SUPPORT_ROOT, "nd-standalone-workflow")), false);
    assert.equal(fs.existsSync(path.join(standalone.root, SUPPORT_ROOT, "nd-standalone-workflow.delegation.json")), false);
  }
  // A managed implementer parent records its authenticated workflow and attempt.
  {
    const managed = supportFixture(t, { managed: true });
    const h = harness(managed.root, managed.extra);
    const a = await allocateSupport(h, managed, "nd-managed", { sourceKind: "workflow" });
    const record = readSupportRecord(a.recordFile);
    assert.equal(record.parent_kind, "workflow");
    assert.equal(record.workflow_id, "wf-nd");
    assert.equal(record.attempt_id, "a".repeat(64));
    assert.equal(record.parent_id, "impl-17");
    assert.equal(record.child_id, a.id);
    assert.equal(record.status, "active");
    assert.equal(record.host.pid, process.pid);
    await h.emit({ id: a.id, parentToolCallId: a.callId, status: "completed" });
    assert.equal(readSupportRecord(a.recordFile).status, "finished");
  }
});

function supportChild(h, fx, allocation) {
  const child = { kind: "sub", name: "explorer", id: allocation.id, parentId: fx.parentAgent.id, depth: 2 };
  h.dispatch("before_agent_start", { prompt: allocation.item.task }, child);
  return { child, write: () => h.dispatch("tool_call", { toolName: "write",
    input: { path: path.relative(fx.root, path.join(allocation.dir, "result.md")).split(path.sep).join("/"), content: "new\n" } }, child) };
}

test("CR-016: ambiguous errors and async acknowledgements retain active support and its write authority", async t => {
  const fx = supportFixture(t), parentGuard = harness(fx.root, fx.extra);
  const allocation = await allocateSupport(parentGuard, fx, "nd-ambiguous");
  const childGuard = harness(fx.root, fx.extra);
  const { write } = supportChild(childGuard, fx, allocation);
  await parentGuard.emit({ id: allocation.id, parentToolCallId: allocation.callId, status: "started" });
  fs.writeFileSync(path.join(allocation.dir, "result.md"), "preserved\n");
  const original = fs.readFileSync(allocation.recordFile);
  assert.equal(write(), undefined, "live child may write before the result");

  for (const event of [
    { toolName: "task", toolCallId: allocation.callId, isError: true,
      content: [{ type: "text", text: "Unknown error" }], details: {} },
    { toolName: "task", toolCallId: allocation.callId, isError: true,
      content: [{ type: "text", text: "Task execution failed: pending acknowledgement" }],
      details: { async: { state: "running" }, results: [] } },
  ]) {
    parentGuard.dispatch("tool_result", event, fx.parentAgent);
    assert.deepEqual(fs.readFileSync(allocation.recordFile), original);
    assert.equal(readSupportRecord(allocation.recordFile).status, "active");
    assert.equal(fs.readFileSync(path.join(allocation.dir, "result.md"), "utf8"), "preserved\n");
    assert.equal(write(), undefined, "retained child remains authorized");
  }
});

test("CR-016: correlated failed result finishes started support and revokes its old envelope", async t => {
  const fx = supportFixture(t), parentGuard = harness(fx.root, fx.extra);
  const allocation = await allocateSupport(parentGuard, fx, "nd-correlated");
  const childGuard = harness(fx.root, fx.extra);
  const { write } = supportChild(childGuard, fx, allocation);
  await parentGuard.emit({ id: allocation.id, parentToolCallId: allocation.callId, status: "started" });
  const output = path.join(allocation.dir, "result.md");
  fs.writeFileSync(output, "kept\n");
  assert.equal(write(), undefined);

  parentGuard.dispatch("tool_result", { toolName: "task", toolCallId: allocation.callId,
    details: { results: [{ id: allocation.id, error: "child failed" }] } }, fx.parentAgent);
  const record = readSupportRecord(allocation.recordFile);
  assert.equal(record.status, "finished");
  assert.ok(record.finished_at);
  assert.equal(fs.readFileSync(output, "utf8"), "kept\n");
  const denied = write();
  assert.equal(denied?.block, true, JSON.stringify(denied));
  assert.match(denied.reason, /active nested support allocation/);
  assert.equal(fs.readFileSync(output, "utf8"), "kept\n");
});

test("CR-016: missing, forged, changed and finished records cannot authorize support writes", async t => {
  const fx = supportFixture(t), parentGuard = harness(fx.root, fx.extra);
  const allocation = await allocateSupport(parentGuard, fx, "nd-record-auth");
  const bytes = fs.readFileSync(allocation.recordFile, "utf8");
  const original = JSON.parse(bytes);
  const liveGuard = harness(fx.root, fx.extra), liveChild = supportChild(liveGuard, fx, allocation);
  assert.equal(liveChild.write(), undefined);

  const denied = (guard, label) => {
    const result = supportChild(guard, fx, allocation).write();
    assert.equal(result?.block, true, label + ": " + JSON.stringify(result));
    assert.match(result.reason, /active nested support allocation/, label);
  };
  fs.rmSync(allocation.recordFile);
  denied(harness(fx.root, fx.extra), "missing on start");
  let result = liveChild.write();
  assert.equal(result?.block, true, "missing after start");
  assert.match(result.reason, /active nested support allocation/);

  for (const [label, change] of [
    ["foreign child", record => { record.child_id = "planner-17.other"; }],
    ["foreign parent", record => { record.parent_id = "other"; }],
    ["foreign host", record => { record.host.pid = process.pid + 1; }],
    ["foreign delegation", record => { record.delegation_id = "other"; }],
    ["finished", record => { record.status = "finished"; record.finished_at = new Date().toISOString(); }],
  ]) {
    const forged = structuredClone(original);
    change(forged);
    fs.writeFileSync(allocation.recordFile, JSON.stringify(forged) + "\n");
    denied(harness(fx.root, fx.extra), label);
    result = liveChild.write();
    assert.equal(result?.block, true, label + " after start");
    assert.match(result.reason, /active nested support allocation/, label);
  }
  const changed = { ...original, started_at: "2026-01-01T00:00:00.000Z" };
  fs.writeFileSync(allocation.recordFile, JSON.stringify(changed) + "\n");
  result = liveChild.write();
  assert.equal(result?.block, true, "repinned active record after start");
  assert.match(result.reason, /active nested support allocation/);
  fs.writeFileSync(allocation.recordFile, bytes);
  assert.equal(liveChild.write(), undefined, "original active record remains usable");
});

test("CR-016: uncorrelated background launch failure finishes reserved sibling but retains started support", async t => {
  const fx = supportFixture(t), h = harness(fx.root, fx.extra);
  const items = ["nd-batch-started", "nd-batch-reserved"].map(name =>
    supportTask({ parentAgent: fx.parentAgent, name, baselineRef: fx.baselineRef }));
  const callId = "call-cr016-batch";
  assert.equal(h.dispatch("tool_call", { toolName: "task", toolCallId: callId, input: batch(...items) }, fx.parentAgent), undefined);
  for (const [index, item] of items.entries()) {
    const spawn = await h.dispatch("before_subagent_spawn", { agent: "explorer", invocationKind: "task",
      spawnKey: nestedChildId(fx.parentAgent.id, item.name), parentToolCallId: callId, itemIndex: index }, fx.parentAgent);
    assert.equal(spawn, undefined, JSON.stringify(spawn));
  }
  const startedId = nestedChildId(fx.parentAgent.id, items[0].name);
  await h.emit({ id: startedId, parentToolCallId: callId, status: "started" });
  const supportDir = path.join(fx.root, SUPPORT_ROOT);
  const startedRecord = path.join(supportDir, items[0].name + ".delegation.json");
  const reservedRecord = path.join(supportDir, items[1].name + ".delegation.json");
  const original = fs.readFileSync(startedRecord);
  h.dispatch("tool_result", { toolName: "task", toolCallId: callId, isError: true,
    content: [{ type: "text", text: "Failed to start background task jobs: launch failed" }],
    details: { results: [] } }, fx.parentAgent);
  assert.deepEqual(fs.readFileSync(startedRecord), original);
  assert.equal(readSupportRecord(startedRecord).status, "active");
  assert.equal(fs.existsSync(path.join(supportDir, items[0].name)), true);
  assert.equal(readSupportRecord(reservedRecord).status, "finished");
  assert.equal(fs.existsSync(path.join(supportDir, items[1].name)), false);
});

// slot-identity: a nonproduction slot changes only for frames that do not contradict what it already knows.
const SLOT_KINDS = {
  "explorer": { role: "explorer", writeIntent: "none", managed: false },
  "read-only worker": { role: "worker", writeIntent: "none", managed: true },
  "support explorer": { role: "explorer", writeIntent: "support_artifacts", managed: false },
};
const SLOT_TERMINALS = ["completed", "failed", "aborted", "cancelled", "vetoed"];
const otherRole = role => role === "worker" ? "explorer" : "worker";

function slotLedger({ role, writeIntent }) {
  const q = createNestedLedger(2);
  const admit = name => {
    q.authorize(name, { envelope: { child: { role }, mutation_boundary: { write_intent: writeIntent } },
      parentToolCallId: "call-" + name, index: 0 });
    return q.admit(name);
  };
  assert.equal(admit("target"), true);
  assert.equal(admit("sibling"), true);
  const frame = { id: "target", agent: role, index: 0, parentToolCallId: "call-target", sessionFile: "sessions/a.jsonl" };
  const wrong = { agent: otherRole(role), index: 1, sessionFile: "sessions/b.jsonl" };
  return { q, admit, frame, wrong };
}

for (const [kind, spec] of Object.entries(SLOT_KINDS)) {
  for (const field of ["agent", "index"]) {
    test(`slot-identity: VP-001 ledger ${kind}: a first start with a wrong ${field} is refused and binds nothing`, () => {
      const { q, frame, wrong } = slotLedger(spec);
      assert.equal(q.lifecycle({ ...frame, sessionFile: wrong.sessionFile, [field]: wrong[field], status: "started" }),
        false, "contradictory first start accepted");
      assert.equal(q.slots.get("target").state, "reserved");
      assert.equal(q.lifecycle({ ...frame, status: "started" }), true);
      assert.equal(q.lifecycle({ ...frame, status: "completed" }), true);
    });
  }
  for (const field of ["agent", "index", "sessionFile"]) {
    for (const status of ["started", ...SLOT_TERMINALS]) {
      test(`slot-identity: VP-001 ledger ${kind}: ${status} with a wrong ${field} after the start is refused`, () => {
        const { q, admit, frame, wrong } = slotLedger(spec);
        assert.equal(q.lifecycle({ ...frame, status: "started" }), true);
        assert.equal(q.lifecycle({ ...frame, [field]: wrong[field], status }), false, "contradictory frame accepted");
        assert.equal(admit("probe"), false, "third child admitted");
        assert.equal(q.lifecycle({ ...frame, status: "completed" }), true, "true terminal refused");
        assert.equal(q.lifecycle({ ...frame, status: "completed" }), false, "replay accepted");
        assert.equal(admit("next"), true);
        assert.equal(admit("over"), false);
      });
    }
  }
}

// The same slot seen through the extension: spawn decisions, support record bytes and child write access.
async function slotHost(t, kind) {
  const { role, writeIntent, managed } = SLOT_KINDS[kind];
  const fx = supportFixture(t, { managed });
  const h = harness(fx.root, fx.extra), owner = fx.parentAgent;
  const spawn = async (name, childRole = "explorer") => {
    const callId = "call-" + name;
    assert.equal(h.dispatch("tool_call", { toolName: "task", toolCallId: callId,
      input: batch(nestedTaskFor(owner, childRole, name)) }, owner), undefined);
    return h.dispatch("before_subagent_spawn", { agent: childRole, invocationKind: "task",
      spawnKey: nestedChildId(owner.id, name), parentToolCallId: callId, itemIndex: 0 }, owner);
  };
  let support = null;
  if (writeIntent === "support_artifacts") {
    const allocation = await allocateSupport(h, fx, "slot-target");
    support = { recordFile: allocation.recordFile, write: supportChild(harness(fx.root, fx.extra), fx, allocation).write };
  } else assert.equal(await spawn("slot-target", role), undefined);
  assert.equal(await spawn("slot-sibling"), undefined);
  const frame = { id: nestedChildId(owner.id, "slot-target"), agent: role, index: 0,
    parentToolCallId: "call-slot-target", sessionFile: path.join(fx.root, "session-a.jsonl") };
  const wrong = { agent: otherRole(role), index: 1, sessionFile: path.join(fx.root, "session-b.jsonl") };
  const refused = async (name, message) => assert.match((await spawn(name))?.reason ?? "admitted", /two active/, message);
  return { h, owner, spawn, refused, support, frame, wrong };
}

for (const kind of Object.keys(SLOT_KINDS)) {
  for (const field of ["agent", "index"]) {
    test(`slot-identity: VP-001 host ${kind}: after a first start with a wrong ${field} a failed background launch still frees the slot`, async t => {
      const { h, owner, spawn, refused, support, frame, wrong } = await slotHost(t, kind);
      await h.emit({ ...frame, [field]: wrong[field], status: "started" });
      h.dispatch("tool_result", { toolName: "task", toolCallId: frame.parentToolCallId, isError: true,
        content: [{ type: "text", text: "Failed to start background task jobs: launch failed" }],
        details: { results: [] } }, owner);
      assert.equal(await spawn("slot-next"), undefined, "contradictory start marked the reserved slot active");
      if (support) assert.equal(readSupportRecord(support.recordFile).status, "finished");
      await refused("slot-over");
    });
  }
  for (const field of ["agent", "index", "sessionFile"]) {
    for (const status of SLOT_TERMINALS) {
      test(`slot-identity: VP-001 host ${kind}: ${status} with a wrong ${field} keeps the slot and support`, async t => {
        const { h, spawn, refused, support, frame, wrong } = await slotHost(t, kind);
        await h.emit({ ...frame, status: "started" });
        const before = support && fs.readFileSync(support.recordFile, "utf8");
        await h.emit({ ...frame, [field]: wrong[field], status });
        if (support) {
          assert.equal(fs.readFileSync(support.recordFile, "utf8"), before, "contradictory terminal rewrote the record");
          assert.equal(support.write(), undefined, "live child lost write access");
        }
        await refused("slot-probe", "contradictory terminal freed the slot");
        await h.emit({ ...frame, status: "completed" });
        if (support) {
          assert.equal(readSupportRecord(support.recordFile).status, "finished");
          assert.equal(support.write()?.block, true);
        }
        assert.equal(await spawn("slot-next"), undefined);
        await h.emit({ ...frame, status: "completed" });
        await refused("slot-over", "replay freed another slot");
      });
    }
  }
}

for (const [label, change] of [
  ["a missing child ID", { id: undefined }],
  ["a wrong child ID", { id: "other" }],
  ["a missing parent call ID", { parentToolCallId: undefined }],
  ["a wrong parent call ID", { parentToolCallId: "call-other" }],
]) {
  for (const status of ["started", "completed"]) {
    test(`slot-identity: VP-002 ${status} with ${label} keeps the slot`, () => {
      const { q, admit, frame } = slotLedger(SLOT_KINDS.explorer);
      assert.equal(q.lifecycle({ ...frame, ...change, status }), false);
      assert.equal(q.slots.get("target").state, "reserved");
      assert.equal(admit("probe"), false);
      assert.equal(q.lifecycle({ ...frame, status: "completed" }), true);
    });
  }
}

for (const [kind, spec] of Object.entries(SLOT_KINDS)) {
  test(`slot-identity: VP-002 ${kind}: ID-only start and terminal are accepted`, () => {
    const { q } = slotLedger(spec);
    const minimal = { id: "target", parentToolCallId: "call-target" };
    assert.equal(q.lifecycle({ ...minimal, status: "started" }), true);
    assert.equal(q.lifecycle({ ...minimal, status: "completed" }), true);
    assert.equal(q.activeCount, 1);
  });
  for (const field of ["agent", "index", "sessionFile"]) {
    test(`slot-identity: VP-002 ${kind}: omitting ${field} after a full start is no contradiction`, () => {
      const { q, frame } = slotLedger(spec);
      const { [field]: _omitted, ...sparse } = frame;
      assert.equal(q.lifecycle({ ...frame, status: "started" }), true);
      assert.equal(q.lifecycle({ ...sparse, status: "started" }), true);
      assert.equal(q.lifecycle({ ...sparse, status: "completed" }), true);
      assert.equal(q.lifecycle({ ...sparse, status: "completed" }), false);
      assert.equal(q.activeCount, 1);
    });
  }
  test(`slot-identity: VP-002 ${kind}: a full failed terminal without a start frees once though its session file never existed`, async t => {
    const { h, spawn, refused, support, frame } = await slotHost(t, kind);
    assert.equal(fs.existsSync(frame.sessionFile), false);
    await h.emit({ ...frame, status: "failed" });
    if (support) assert.equal(readSupportRecord(support.recordFile).status, "finished");
    assert.equal(await spawn("slot-next"), undefined);
    await h.emit({ ...frame, status: "failed" });
    await refused("slot-over", "replay freed another slot");
  });
}

test("slot-identity: VP-003 the production callback releases once when start and settlement spell one session file differently", t => {
  const base = fs.mkdtempSync(path.join(os.tmpdir(), "nd-slot-"));
  t.after(() => fs.rmSync(base, { recursive: true, force: true }));
  const started = path.join(base, "session.jsonl");
  const settled = base + "/./session.jsonl";
  fs.writeFileSync(started, "{}\n");
  assert.notEqual(started, settled);
  assert.equal(fs.realpathSync.native(started), fs.realpathSync.native(settled));
  const q = createNestedLedger(2);
  q.authorize("writer", { envelope: { child: { role: "worker" }, mutation_boundary: { write_intent: "production" } },
    parentToolCallId: "call-writer", index: 0 });
  assert.equal(q.admit("writer"), true);
  const onEvent = q.lifecycle;
  const frame = { id: "writer", agent: "worker", index: 0, parentToolCallId: "call-writer" };
  assert.equal(onEvent({ ...frame, sessionFile: started, status: "started" }), true);
  assert.equal(onEvent({ ...frame, sessionFile: settled, status: "completed" }), true);
  assert.equal(onEvent({ ...frame, sessionFile: settled, status: "completed" }), false);
  assert.equal(q.activeCount, 0);
});
