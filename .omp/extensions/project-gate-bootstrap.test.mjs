import assert from "node:assert/strict";
import { existsSync } from "node:fs";
import { mkdtemp, rm } from "node:fs/promises";
import { tmpdir } from "node:os";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import test from "node:test";

const repositoryRoot = resolve(dirname(fileURLToPath(import.meta.url)), "../..");
const extensionPath = join(repositoryRoot, ".omp", "extensions", "project-gate-bootstrap.mjs");
const extensionAvailable = existsSync(extensionPath);

function plannedExtensionGuard(t) {
  if (!extensionAvailable) {
    t.skip("planned missing contract: .omp/extensions/project-gate-bootstrap.mjs");
    return false;
  }
  return true;
}

async function loadExtension(t) {
  if (!plannedExtensionGuard(t)) return null;
  const extension = await import(`${new URL("./project-gate-bootstrap.mjs", import.meta.url).href}?test=${Date.now()}`);
  assert.equal(typeof extension.default, "function");
  return extension.default;
}

function captureHandler(factory) {
  let handler;
  const pi = {
    on(event, registered) {
      assert.equal(event, "before_agent_start");
      handler = registered;
    },
  };
  factory(pi);
  assert.equal(typeof handler, "function");
  return handler;
}

test("planned OMP bootstrap extension exists before contract import", (t) => {
  assert.ok(
    extensionAvailable,
    "planned missing contract: .omp/extensions/project-gate-bootstrap.mjs",
  );
  if (!extensionAvailable) t.diagnostic("The OMP adapter is intentionally absent before implementation.");
});

test("confirmed implementer receives one hidden bootstrap per extension runtime", async (t) => {
  const factory = await loadExtension(t);
  if (!factory) return;

  const handler = captureHandler(factory);
  const first = await handler(
    { type: "before_agent_start", prompt: "implement" },
    { agent: { kind: "sub", name: "implementer" }, cwd: repositoryRoot },
  );
  assert.ok(first?.message);
  assert.equal(first.message.display, false);

  const second = await handler(
    { type: "before_agent_start", prompt: "continue" },
    { agent: { kind: "sub", name: "implementer" }, cwd: repositoryRoot },
  );
  assert.equal(second, undefined);
});

test("unknown identity and other roles do not consume the implementer latch", async (t) => {
  const factory = await loadExtension(t);
  if (!factory) return;

  const handler = captureHandler(factory);
  assert.equal(
    await handler(
      { type: "before_agent_start", prompt: "unknown" },
      { agent: { kind: "sub" }, cwd: repositoryRoot },
    ),
    undefined,
  );
  assert.equal(
    await handler(
      { type: "before_agent_start", prompt: "tester" },
      { agent: { kind: "sub", name: "tester" }, cwd: repositoryRoot },
    ),
    undefined,
  );

  const implementer = await handler(
    { type: "before_agent_start", prompt: "implementer" },
    { agent: { kind: "sub", name: "implementer" }, cwd: repositoryRoot },
  );
  assert.ok(implementer?.message);
});

test("main agents are ignored and fresh extension factories get fresh latches", async (t) => {
  const factory = await loadExtension(t);
  if (!factory) return;

  const firstHandler = captureHandler(factory);
  assert.equal(
    await firstHandler(
      { type: "before_agent_start", prompt: "main" },
      { agent: { kind: "main", name: "implementer" }, cwd: repositoryRoot },
    ),
    undefined,
  );
  assert.ok(
    (await firstHandler(
      { type: "before_agent_start", prompt: "child" },
      { agent: { kind: "sub", name: "implementer" }, cwd: repositoryRoot },
    ))?.message,
  );

  const secondHandler = captureHandler(factory);
  assert.ok(
    (await secondHandler(
      { type: "before_agent_start", prompt: "new runtime" },
      { agent: { kind: "sub", name: "implementer" }, cwd: repositoryRoot },
    ))?.message,
  );
});

test("confirmed implementer gets a fallback message when OMP cwd has no gate", async (t) => {
  const factory = await loadExtension(t);
  if (!factory) return;

  const emptyRoot = await mkdtemp(join(tmpdir(), "omp empty gate "));
  t.after(() => rm(emptyRoot, { recursive: true, force: true }));
  const handler = captureHandler(factory);
  const result = await handler(
    { type: "before_agent_start", prompt: "fallback" },
    { agent: { kind: "sub", name: "implementer" }, cwd: emptyRoot },
  );
  assert.ok(result?.message);
  assert.equal(result.message.display, false);
});
