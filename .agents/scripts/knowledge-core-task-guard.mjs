/** Candidate core task admission, independent of advisor/native enrollment.
 * An active worktree lease excludes all task calls except the exact one main
 * mutation/reviewer task. This is a cooperating OMP hook, not a sandbox or
 * installed-runtime certification. No candidate discovery before lease.
 */
import fs from 'node:fs';
import path from 'node:path';
import crypto from 'node:crypto';
import { spawnSync } from 'node:child_process';

const ROOT = '.agents/orchestration/runtime/';
const LEASE = ROOT + '.knowledge-core-worktree-lease.json';
const SHA = /^[a-f0-9]{64}$/;
const ID = /^[A-Za-z0-9_-]{1,80}$/;
const DISPATCH = /^[A-Za-z0-9][A-Za-z0-9._:-]{0,127}$/;
const MARKER = 'KNOWLEDGE_CORE_BOUNDARY ';
const hash = bytes => crypto.createHash('sha256').update(bytes).digest('hex');
const fail = reason => ({ block: true, reason: 'Knowledge core candidate: ' + reason });

function safeFile(root, ref, missing = false) {
  if (typeof ref !== 'string' || ref.includes('\\') || path.isAbsolute(ref) ||
      ref.split('/').some(p => !p || p === '.' || p === '..' || p.includes(':')))
    throw new Error('unsafe runtime reference');
  let file = fs.realpathSync(root);
  const parts = ref.split('/');
  for (let i = 0; i < parts.length; i++) {
    file = path.join(file, parts[i]);
    let st;
    try { st = fs.lstatSync(file); }
    catch (e) { if (missing && e.code === 'ENOENT') return null; throw e; }
    if (st.isSymbolicLink() || (i < parts.length - 1 ? !st.isDirectory() : !st.isFile()))
      throw new Error('unsafe runtime entry');
  }
  return file;
}

function read(root, ref, missing = false) {
  const file = safeFile(root, ref, missing);
  if (file === null) return null;
  const raw = fs.readFileSync(file);
  return { raw, value: JSON.parse(raw.toString('utf8')) };
}

function evidence(root, workflow, ptr) {
  if (!ptr || Object.keys(ptr).sort().join(',') !== 'ref,sha256' ||
      typeof ptr.ref !== 'string' || !ptr.ref.startsWith(ROOT + workflow + '-evidence/') ||
      !SHA.test(ptr.sha256 ?? '')) throw new Error('invalid evidence pointer');
  const data = read(root, ptr.ref);
  if (hash(data.raw) !== ptr.sha256) throw new Error('evidence digest mismatch');
  return data.value;
}

function store(root, workflow, suffix, value) {
  const ref = ROOT + workflow + '-evidence/core-task-' + crypto.randomBytes(16).toString('hex') + '-' + suffix + '.json';
  // Evidence parent must already exist; no guessed or created directories.
  const anchor = safeFile(root, ROOT + workflow + '.json');
  if (!anchor || !fs.lstatSync(path.join(path.dirname(anchor), workflow + '-evidence')).isDirectory() ||
      fs.lstatSync(path.join(path.dirname(anchor), workflow + '-evidence')).isSymbolicLink())
    throw new Error('unsafe evidence directory');
  const file = path.join(fs.realpathSync(root), ref);
  if (safeFile(root, ref, true) !== null) throw new Error('evidence already exists');
  const bytes = Buffer.from(JSON.stringify(value) + '\n');
  const fd = fs.openSync(file, 'wx');
  try { fs.writeFileSync(fd, bytes); fs.fsyncSync(fd); } finally { fs.closeSync(fd); }
  return { ref, sha256: hash(bytes) };
}

function publish(root, workflow, expected, request) {
  const args = ['.agents/scripts/knowledge_runtime.py', '--root', '.', '--state', ROOT + workflow + '.json',
    '--phase', 'activation-publish', '--publish-operation', 'claim', '--expected-state-sha256', expected,
    '--core-request', request.ref];
  let result = spawnSync('python', args, { cwd: root, encoding: 'utf8', timeout: 45000, windowsHide: true, maxBuffer: 8 * 1024 * 1024 });
  if (result.error?.code === 'ENOENT' && process.platform !== 'win32')
    result = spawnSync('python3', args, { cwd: root, encoding: 'utf8', timeout: 45000, maxBuffer: 8 * 1024 * 1024 });
  if (result.error || result.status !== 0) throw new Error('claim refused: ' + (result.stdout || result.error?.message || '').slice(0, 800));
  const output = JSON.parse(result.stdout);
  if (output.outcome !== 'claimed' || output.transition_authorized !== false || !SHA.test(output.state_sha256 ?? ''))
    throw new Error('unexpected claim output');
  return output;
}

export function createCoreTaskGuard(run = publish) {
  function before(event, ctx) {
    if (event?.toolName !== 'task') return undefined;
    const items = Array.isArray(event.input?.tasks) ? event.input.tasks : [event.input];
    const marked = items.some(item => typeof item?.task === 'string' && item.task.includes(MARKER));
    if (!ctx?.cwd) return marked ? fail('explicit core task requires workspace identity') : undefined;
    try {
      const entry = read(ctx.cwd, LEASE, true);
      if (!entry) return marked ? fail('explicit core task requires an armed lease') : undefined;
      const lease = entry.value;
      if (lease?.contract !== 'knowledge-core-worktree-lease/v1' || !ID.test(lease.workflow_id ?? ''))
        return fail('unusable worktree lease');
      if (ctx.agent?.kind !== 'main' || !ctx.sessionManager?.getSessionFile?.() ||
          typeof event.toolCallId !== 'string' || !event.toolCallId.trim() || items.length !== 1)
        return fail('one identified main task required while worktree is leased');
      const workflow = lease.workflow_id;
      const boundary = evidence(ctx.cwd, workflow, lease.boundary);
      const current = read(ctx.cwd, ROOT + workflow + '.json');
      const state = current.value;
      const k = state?.execution?.project_knowledge;
      if (state?.workflow_id !== workflow || state.workflow_definition_version !== 6 ||
          !['wf_feature_development','wf_bug_resolving','wf_quick_update'].includes(state.workflow_name) ||
          state.status !== 'running' || k?.mode !== 'knowledge-v2' ||
          k.adoption_ref !== 'workflow-definition:6/default-knowledge-v2' ||
          Object.hasOwn(k, 'native_guard') || Object.hasOwn(k, 'native_adoption_ref') || k.dispatch_claim)
        return fail('candidate state or active claim unavailable');
      const key = boundary.contract === 'knowledge-core-review-boundary/v1' ? 'expected_review' : 'outstanding_boundary';
      const active = k[key];
      if (!['knowledge-core-boundary/v1','knowledge-core-review-boundary/v1'].includes(boundary.contract) ||
          active?.ref !== lease.boundary.ref || active?.sha256 !== lease.boundary.sha256 ||
          k[key === 'expected_review' ? 'outstanding_boundary' : 'expected_review'] ||
          boundary.workflow_id !== workflow || boundary.state !== state.current_state ||
          boundary.role !== state.active_agent || boundary.intent_digest !== k.intent?.sha256 ||
          !DISPATCH.test(boundary.dispatch_id ?? ''))
        return fail('lease and current outstanding boundary differ');
      const item = items[0];
      const expected = MARKER + boundary.dispatch_id + ' ' + active.sha256;
      if (item?.agent !== boundary.role || typeof item.task !== 'string' ||
          item.task.split(/\r?\n/).filter(line => line.startsWith(MARKER)).join('\n') !== expected)
        return fail('task role or exact boundary marker mismatch');
      const claim = store(ctx.cwd, workflow, 'claim', { contract: 'knowledge-core-dispatch-claim/v1',
        workflow_id: workflow, boundary: active, dispatch_id: boundary.dispatch_id,
        intent_digest: boundary.intent_digest });
      const request = store(ctx.cwd, workflow, 'request', { boundary: active, claim });
      run(ctx.cwd, workflow, hash(current.raw), request);
      // Verify publication independently, not only the subprocess outcome.
      const persisted = read(ctx.cwd, ROOT + workflow + '.json').value.execution?.project_knowledge?.dispatch_claim;
      if (persisted?.ref !== claim.ref || persisted?.sha256 !== claim.sha256)
        return fail('durable claim publication unavailable');
      return undefined;
    } catch (error) { return fail(error.message); }
  }
  return { before };
}
