import assert from 'node:assert/strict';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { test } from 'node:test';
import { createPlaywrightRuntimeLifecycle, registerPlaywrightRuntimeLifecycle } from './playwright-runtime-cleanup.mjs';

function withScratch(testFn) {
  const root = fs.mkdtempSync(path.join(os.tmpdir(), 'omp-pw-test-'));
  try { testFn(root); } finally { fs.rmSync(root, { recursive: true, force: true }); }
}

test('isolates, cleans and reuses a private output location without touching neighbors', () => withScratch(root => {
  const env = {};
  const life = createPlaywrightRuntimeLifecycle({ env, tempDir: root, uid: 'one', pid: 123 });
  life.start();
  assert.equal(env.PLAYWRIGHT_MCP_OUTPUT_DIR, life.outputDir);
  const untouched = path.join(root, 'keep.txt');
  fs.writeFileSync(untouched, 'keep');
  fs.mkdirSync(life.outputDir);
  fs.writeFileSync(path.join(life.outputDir, 'page.yml'), 'generated');
  life.clean();
  assert.equal(fs.existsSync(life.outputDir), false);
  assert.equal(fs.readFileSync(untouched, 'utf8'), 'keep');
  fs.mkdirSync(life.outputDir);
  fs.writeFileSync(path.join(life.outputDir, 'console.log'), 'generated');
  life.shutdown();
  assert.equal(fs.existsSync(life.outputDir), false);
  assert.equal(env.PLAYWRIGHT_MCP_OUTPUT_DIR, undefined);
}));

test('respects an external output location and never takes ownership', () => withScratch(root => {
  const external = path.join(root, 'owned-by-user');
  fs.mkdirSync(external);
  fs.writeFileSync(path.join(external, 'important.yml'), 'keep');
  const env = { PLAYWRIGHT_MCP_OUTPUT_DIR: external };
  const life = createPlaywrightRuntimeLifecycle({ env, tempDir: root, uid: 'two', pid: 123 });
  life.start();
  life.clean();
  life.shutdown();
  assert.equal(env.PLAYWRIGHT_MCP_OUTPUT_DIR, external);
  assert.equal(fs.readFileSync(path.join(external, 'important.yml'), 'utf8'), 'keep');
}));

test('refuses to remove symlink-like output entries', () => {
  let removed = false;
  const life = createPlaywrightRuntimeLifecycle({
    env: {}, tempDir: os.tmpdir(), uid: 'three', pid: 123,
    inspect: () => ({ isSymbolicLink: () => true, isDirectory: () => false }),
    remove: () => { removed = true; },
  });
  life.start();
  life.clean();
  assert.equal(removed, false);
});

test('only cleans after settled main-agent work or shutdown', () => {
  const handlers = new Map();
  const events = [];
  registerPlaywrightRuntimeLifecycle(
    { on: (name, handler) => handlers.set(name, handler) },
    {
      start: () => events.push('start'),
      clean: () => events.push('clean'),
      shutdown: () => events.push('shutdown'),
    },
  );
  assert.deepEqual([...handlers.keys()], ['session_start', 'agent_end', 'session_shutdown']);
  handlers.get('session_start')();
  handlers.get('agent_end')({ willContinue: true }, { agent: { kind: 'main' } });
  handlers.get('agent_end')({ awaitingAsyncWork: true }, { agent: { kind: 'main' } });
  handlers.get('agent_end')({}, { agent: { kind: 'sub' } });
  assert.deepEqual(events, ['start']);
  handlers.get('agent_end')({}, { agent: { kind: 'main' } });
  handlers.get('session_shutdown')();
  assert.deepEqual(events, ['start', 'clean', 'shutdown']);
});
