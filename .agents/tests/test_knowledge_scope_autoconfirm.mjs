import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { execFileSync } from 'node:child_process';
import { fileURLToPath } from 'node:url';
import { createCoreTaskGuard } from '../scripts/knowledge-core-task-guard.mjs';

// The grant confirmation (authorize_scope), its auto-confirm flag and its UI are
// retired (TASK-011 / CHG-013). These tests pin that the flag is gone and has no
// effect: only a `TARGETS:` declaration admits an external writer, whatever the
// environment or the host UI says.
const REPO_ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '../..');
const FLAG = 'OMP_SCOPE_AUTO_CONFIRM';
const TARGET = 'src/a.py';

function withFlag(value, body) {
  return async t => {
    const saved = process.env[FLAG];
    if (value === undefined) delete process.env[FLAG]; else process.env[FLAG] = value;
    try { await body(t); }
    finally { if (saved === undefined) delete process.env[FLAG]; else process.env[FLAG] = saved; }
  };
}

function fixture(t) {
  const base = fs.realpathSync.native(fs.mkdtempSync(path.join(os.tmpdir(), 'scope-autoconfirm-')));
  t.after(() => fs.rmSync(base, { recursive: true, force: true, maxRetries: 5, retryDelay: 50 }));
  const root = path.join(base, 'repo');
  const sessions = path.join(base, 'sessions');
  fs.mkdirSync(root, { recursive: true });
  fs.mkdirSync(sessions, { recursive: true });
  const git = args => execFileSync('git', args, { cwd: root, encoding: 'utf8', stdio: ['ignore', 'pipe', 'pipe'] });
  git(['init', '-q']);
  git(['config', 'user.email', 'scope@example.test']);
  git(['config', 'user.name', 'scope']);
  const orchestration = path.join(root, '.agents/orchestration');
  fs.mkdirSync(orchestration, { recursive: true });
  fs.copyFileSync(path.join(REPO_ROOT, '.agents/orchestration/runtime-state.common.schema.json'),
    path.join(orchestration, 'runtime-state.common.schema.json'));
  fs.cpSync(path.join(REPO_ROOT, '.agents/orchestration/wf_quick_update'),
    path.join(orchestration, 'wf_quick_update'), { recursive: true });
  fs.cpSync(path.join(REPO_ROOT, '.omp/agents'), path.join(root, '.omp/agents'), { recursive: true });
  fs.mkdirSync(path.join(root, 'src'), { recursive: true });
  fs.writeFileSync(path.join(root, TARGET), 'a = 1\n');
  fs.writeFileSync(path.join(root, 'src/b.py'), 'b = 1\n');
  git(['add', '-A']);
  git(['-c', 'commit.gpgsign=false', 'commit', '-q', '-m', 'fixture']);
  const sessionFile = path.join(sessions, 'main.jsonl');
  fs.writeFileSync(sessionFile, '{"type":"session"}\n');
  // No UI at all: nothing here can confirm anything.
  const main = (overrides = {}) => ({ cwd: root, agent: { kind: 'main' },
    sessionManager: { getSessionFile: () => sessionFile }, ...overrides });
  const g = createCoreTaskGuard({}, {});
  g.attach(main(), () => { throw Error('unexpected host channel request'); });
  t.after(() => g.shutdown());
  return { root, main, guard: g };
}

let seq = 0;
async function dispatch(f, task, ctx = f.main()) {
  const id = `autoconfirm-${++seq}`;
  const before = f.guard.before({ toolName: 'task', toolCallId: id,
    input: { tasks: [{ agent: 'implementer', task }] } }, ctx);
  const spawn = await f.guard.spawn({ parentToolCallId: id, itemIndex: 0, agent: 'implementer',
    invocationKind: 'task' }, ctx);
  return { before, spawn };
}
const refused = ({ before, spawn }) => before?.block === true || spawn?.block === true;

test('the scope confirmation and verification entrypoints no longer exist, flag or not', async t => {
  for (const value of [undefined, '1']) {
    await withFlag(value, async inner => {
      const f = fixture(inner);
      assert.equal('authorizeScope' in f.guard, false, `authorizeScope must be gone (flag=${value})`);
      assert.equal('verifyScope' in f.guard, false, `verifyScope must be gone (flag=${value})`);
    })(t);
  }
});

test('flag=1 does not admit a writer without a TARGETS declaration, with or without a UI', withFlag('1', async t => {
  const f = fixture(t);
  assert.equal(refused(await dispatch(f, 'Assignment')), true, 'headless, undeclared writer');
  const confirming = f.main({ hasUI: true, ui: { confirm: async () => true, notify: () => {} } });
  assert.equal(refused(await dispatch(f, 'Assignment', confirming)), true, 'confirming UI, undeclared writer');
}));

test('flag=1 does not turn a legacy DIRECT_SCOPE marker into an admission', withFlag('1', async t => {
  const f = fixture(t);
  const verdict = await dispatch(f, 'Assignment\nDIRECT_SCOPE 00000000-0000-0000-0000-000000000000 0');
  assert.equal(refused(verdict), true);
}));

for (const [label, value] of [['unset', undefined], ['1', '1'], ['"true"', 'true']]) {
  test(`a TARGETS declaration admits the same writer with the flag ${label}`, withFlag(value, async t => {
    const f = fixture(t);
    const verdict = await dispatch(f, `Assignment\nTARGETS: ${TARGET}`);
    assert.notEqual(verdict.before?.block, true, verdict.before?.reason);
    assert.notEqual(verdict.spawn?.block, true, verdict.spawn?.reason);
  }));
}
