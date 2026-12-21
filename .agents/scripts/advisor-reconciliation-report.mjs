/** Human-readable, non-authoritative projection of the persisted advisor ledger.
 * Never collects transcripts, dispatches agents or changes checkpoint verdicts. */
import fs from 'node:fs';
import path from 'node:path';
import { createHash } from 'node:crypto';
import { ledgerPath, loadLedger, loadWorkflowRuntime, unresolvedConcerns } from './advisor-reconciliation-core.mjs';

export function advisorMarkdownReportRef(workflowId) {
  if (typeof workflowId !== 'string' || !/^[A-Za-z0-9_-]{1,80}$/.test(workflowId))
    throw new Error('invalid workflow_id');
  return `.agents/orchestration/runtime/${workflowId}-evidence/advisor-reconciliation-report.md`;
}
const scalar = value => String(value ?? '—').replace(/[\u0000-\u001f\u007f]/g, ' ').trim() || '—';
const cell = value => scalar(value).replaceAll('|', '\\|').replaceAll('`', '\\`');
const ref = value => typeof value === 'string' ? scalar(value) : '—';
const point = text => String(text ?? '').replace(/\r\n?/g, '\n').split('\n')
  .map(line => `> ${line.replace(/[\u0000-\u0008\u000b\u000c\u000e-\u001f]/g, '')}`).join('\n');

export function advisorConcernReportStatus(concern, ledger, outstandingIds = null) {
  const outstanding = outstandingIds || new Set(unresolvedConcerns(ledger).map(c => c.id));
  const material = ['concern', 'blocker'].includes(concern.severity);
  if (concern.resolution?.needs_revalidation ||
      (concern.resolution && concern.resolution.review_sha256 !== ledger.checkpoint?.review_sha256))
    return 'NEEDS_REVALIDATION';
  if (material && outstanding.has(concern.id) &&
      !['open', 'needs_evidence'].includes(concern.status))
    return 'UNRESOLVED';
  return ({
    open: 'UNRESOLVED', needs_evidence: 'NEEDS_EVIDENCE',
    resolved: 'RESOLVED', suppressed: 'SUPPRESSED',
    invalid: 'INVALID', superseded: 'SUPERSEDED',
    deferred: 'DEFERRED', informational: 'INFORMATIONAL'
  })[concern.status] || 'UNRESOLVED';
}

/** Checkpoint is the only advisor mode; a retired observe/enforce record is never presented as a mode. */
function advisorModeLabel(runtime) {
  const mode = runtime?.execution?.advisor_reconciliation?.mode;
  return mode === 'checkpoint' ? mode : mode === undefined || mode === null ? 'unenrolled' : 'retired';
}

export function renderAdvisorReconciliationReport(ledger, runtime = null) {
  const cp = ledger.checkpoint || {};
  const collection = cp.collection || { status: 'unverified', known_gaps: ledger.scan?.issues || [] };
  const pending = ledger.pending_review;
  const mode = advisorModeLabel(runtime);
  const outstanding = new Set(unresolvedConcerns(ledger).map(c => c.id));
  const sessions = ledger.inventory?.sessions || [];
  const concerns = [...(ledger.concerns || [])].sort((a,b)=>String(a.id).localeCompare(String(b.id)));
  const statuses = concerns.map(c => advisorConcernReportStatus(c, ledger, outstanding));
  const count = key => statuses.filter(s => s === key).length;
  const knownGaps = [...new Set([
    ...(collection.known_gaps || []),
    ...(ledger.scan?.issues || []),
    ...(ledger.inventory?.native_gaps || [])
  ])];
  const hasReceipt = cp.reconciliation?.completed === true &&
    cp.reconciliation?.collection_status === 'complete' &&
    !cp.reconciliation?.invalidated;
  const lines = [
    '# Advisor Reconciliation Report',
    '',
    '> **Diagnostic snapshot only.** The Concern Ledger and read-only `check` command are authoritative.',
    '> `coverage_certified: false`: this report does not prove exhaustive advisor delivery or async settlement.',
    '',
    '## Execution',
    '',
    `- Workflow: \`${scalar(ledger.workflow_id)}\``,
    `- Mode: \`${scalar(mode)}\``,
    `- Review state / cycle: \`${scalar(cp.review_state)}\` / \`${scalar(cp.review_cycle)}\``,
    `- Review report: \`${ref(cp.review_ref)}\``,
    `- Collection: **${scalar(collection.status)}**`,
    `- Reviewer obligation: **${scalar(pending?.state || 'unobserved')}**`,
    `- Successful receipt: **${hasReceipt ? 'yes' : 'no'}**`,
    `- Known-source sessions scanned: **${Number.isSafeInteger(collection.sessions_scanned) ? collection.sessions_scanned : 'unknown'}**`,
    `- Registered sessions: ${sessions.length} (main: ${sessions.filter(s=>s.kind==='main').length}, subagents: ${sessions.filter(s=>s.kind==='sub').length})`,
    '- Coverage certified: **false**',
    '',
    '## Concern disposition summary',
    '',
    '| Total | Unresolved | Needs evidence | Needs revalidation | Resolved | Suppressed | Deferred | Other decisions |',
    '| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |',
    `| ${concerns.length} | ${count('UNRESOLVED')} | ${count('NEEDS_EVIDENCE')} | ${count('NEEDS_REVALIDATION')} | ${count('RESOLVED')} | ${count('SUPPRESSED')} | ${count('DEFERRED')} | ${count('INVALID')+count('SUPERSEDED')+count('INFORMATIONAL')} |`,
    '',
    `- Outstanding material concerns (ledger verdict): **${outstanding.size}**`,
    '- **SUPPRESSED is distinct from RESOLVED.** It requires an explicit recorded decision, owner, approval reference, and hash-pinned workflow-local evidence.',
    '- A reopened/stale disposition is shown as NEEDS_REVALIDATION, not as RESOLVED or SUPPRESSED.',
    '',
    '## Collection and coverage gaps',
    '',
    ...(knownGaps.length ? knownGaps.map(x=>`- \`${scalar(x).replaceAll('`', '\\`')}\``) :
      ['- No *known* collection gaps recorded. This does not establish exhaustive coverage.']),
    '',
    '## Advisor concerns and notes',
    ''
  ];
  if (!concerns.length) {
    lines.push(collection.status === 'complete'
      ? '_No advisor concerns discovered in the registered sources. Coverage is not certified._'
      : '_No concerns discovered yet; collection is incomplete/unverified, so zero is not a clean result._');
  }
  for (const concern of concerns) {
    const status = advisorConcernReportStatus(concern, ledger, outstanding);
    const resolution = concern.resolution;
    lines.push(
      `### ${scalar(concern.id)} — ${status}`, '',
      `- Severity: **${scalar(concern.severity)}**; ledger disposition: \`${scalar(concern.status)}\``,
      `- Target: ${cell(concern.target)}`,
      `- Issue: ${cell(concern.issue)}`,
      `- Impact: ${cell(concern.impact)}`,
      `- Recommended action: ${cell(concern.action)}`,
      `- Sources: ${(concern.source_refs || []).map(s=>`\`${scalar(s.record_key)}\``).join(', ') || '—'}`,
      `- Decision owner: ${scalar(resolution?.owner)}`,
      `- Decision reason: ${scalar(resolution?.reason)}`,
      `- Approval evidence: ${resolution?.approval_ref ? `\`${scalar(resolution.approval_ref)}\`` : '—'}`,
      `- Decision evidence: ${(resolution?.evidence_refs || []).map(e=>`\`${scalar(e.path)}\` (SHA-256 \`${scalar(e.sha256)}\`)`).join('; ') || '—'}`,
      `- Needs revalidation: **${resolution?.needs_revalidation ? 'yes' : 'no'}**`,
      '', '**Original advisor note**', '',
      point(concern.note || concern.issue), ''
    );
  }
  lines.push('', '_Regenerate with `node .agents/scripts/advisor-reconcile.mjs report --root . --workflow-id <id>`. This never scans transcripts or alters the ledger._', '');
  return lines.join('\n');
}

export function writeAdvisorReconciliationMarkdownReport(root, ledger, runtime = null) {
  const reportRef = advisorMarkdownReportRef(ledger.workflow_id);
  const reportFile = path.resolve(root, reportRef);
  const expectedDir = path.dirname(ledgerPath(root, ledger.workflow_id));
  if (path.dirname(reportFile) !== expectedDir) throw new Error('unsafe_advisor_report_path');
  fs.mkdirSync(expectedDir, { recursive: true });
  const content = renderAdvisorReconciliationReport(ledger, runtime);
  const temporary = `${reportFile}.${process.pid}.${Date.now()}.tmp`;
  try {
    fs.writeFileSync(temporary, content, { flag:'wx', mode:0o600 });
    fs.renameSync(temporary, reportFile);
  } finally { if (fs.existsSync(temporary)) fs.unlinkSync(temporary); }
  return { report_ref: reportRef, report_status: 'written' };
}


/** Versioned, allowlisted, deterministic browser projection. No transcript reads. */
const sha256 = data => createHash('sha256').update(data).digest('hex');
const isObject = value => value !== null && typeof value === 'object' && !Array.isArray(value);
const asText = value => typeof value === 'string' ? value : null;
const asArray = value => Array.isArray(value) ? value : [];
const asCount = value => Number.isSafeInteger(value) && value >= 0 ? value : null;
const statusNames = ['UNRESOLVED', 'NEEDS_EVIDENCE', 'NEEDS_REVALIDATION',
  'RESOLVED', 'SUPPRESSED', 'DEFERRED', 'INVALID', 'SUPERSEDED', 'INFORMATIONAL'];

export function advisorReportRef(workflowId) {
  if (typeof workflowId !== 'string' || !/^[A-Za-z0-9_-]{1,80}$/.test(workflowId))
    throw new Error('invalid workflow_id');
  return '.agents/orchestration/runtime/' + workflowId +
    '-evidence/advisor-reconciliation-report.html';
}

export function buildAdvisorReportSnapshot(ledger, runtime, metadata = {}) {
  if (!isObject(ledger) || ledger.contract !== 'advisor-reconciliation/v1' ||
      !Array.isArray(ledger.concerns) || !isObject(ledger.checkpoint) ||
      !isObject(ledger.scan) || !isObject(ledger.inventory))
    throw new Error('invalid_report_ledger');
  if (!isObject(runtime) || runtime.workflow_id !== ledger.workflow_id ||
      typeof runtime.workflow_name !== 'string')
    throw new Error('invalid_report_runtime');
  advisorReportRef(ledger.workflow_id);
  const cp = ledger.checkpoint;
  const pending = ledger.pending_review;
  const collection = cp.collection || {};
  const scanIssues = asArray(ledger.scan.issues);
  const sessions = asArray(ledger.inventory.sessions);
  const gaps = [...new Set([...asArray(collection.known_gaps), ...scanIssues,
    ...asArray(ledger.inventory.native_gaps)].filter(v => typeof v === 'string'))].sort();
  const outstanding = new Set(unresolvedConcerns(ledger).map(c => c.id));
  const concerns = ledger.concerns.map(c => {
    if (!isObject(c) || typeof c.id !== 'string' || !Array.isArray(c.source_refs))
      throw new Error('invalid_report_concern');
    const resolution = isObject(c.resolution) ? c.resolution : null;
    const displayStatus = advisorConcernReportStatus(c, ledger, outstanding);
    const material = ['concern', 'blocker'].includes(c.severity);
    return {
      id: c.id, severity: asText(c.severity), target: asText(c.target),
      issue: asText(c.issue), impact: asText(c.impact), action: asText(c.action),
      note: asText(c.note), ledger_status: asText(c.status),
      display_status: displayStatus, material_outstanding: material && outstanding.has(c.id),
      anomaly: material && outstanding.has(c.id) &&
        !['open', 'needs_evidence'].includes(c.status) &&
        displayStatus !== 'NEEDS_REVALIDATION',
      sources: c.source_refs.map(s => ({
        record_key: asText(s?.record_key), delivery: asText(s?.delivery)
      })),
      resolution: resolution ? {
        reason: asText(resolution.reason), owner: asText(resolution.owner),
        approval_ref: asText(resolution.approval_ref),
        review_sha256: asText(resolution.review_sha256),
        related_finding_id: asText(resolution.related_finding_id),
        superseded_by: asText(resolution.superseded_by),
        verification: asText(resolution.verification),
        needs_revalidation: Boolean(resolution.needs_revalidation),
        evidence_refs: asArray(resolution.evidence_refs).map(e => ({
          path: asText(e?.path), sha256: asText(e?.sha256)
        }))
      } : null
    };
  }).sort((a,b) => a.id.localeCompare(b.id));
  const summary = { total: concerns.length, outstanding_material: outstanding.size,
    by_display_status: Object.fromEntries(statusNames.map(status =>
      [status, concerns.filter(c => c.display_status === status).length])) };
  const receipt = cp.reconciliation;
  return {
    schema: 'advisor-reconciliation-report/v1',
    generated_at: asText(metadata.generated_at) || new Date().toISOString(),
    source: {
      ledger_sha256: asText(metadata.ledger_sha256) || sha256(JSON.stringify(ledger)),
      scope: 'registered_known_sources_only', coverage_certified: false
    },
    workflow: {
      id: ledger.workflow_id, name: runtime.workflow_name,
      mode: advisorModeLabel(runtime),
      current_state: asText(runtime.current_state),
      review_state: asText(cp.review_state), review_cycle: asCount(cp.review_cycle),
      review_report_ref: asText(cp.review_ref)
    },
    collection: {
      status: asText(collection.status) || 'unverified',
      sessions_scanned: asCount(collection.sessions_scanned),
      registered_main: sessions.filter(s => s.kind === 'main').length,
      registered_children: sessions.filter(s => s.kind === 'sub').length,
      known_gaps: gaps
    },
    checkpoint: {
      pending_review_state: asText(pending?.state) || 'unobserved',
      receipt_recorded: receipt?.completed === true &&
        receipt?.collection_status === 'complete' && !receipt?.invalidated,
      receipt_invalidated: Boolean(receipt?.invalidated),
      authorization: 'not_evaluated_in_report'
    },
    summary, concerns, raw_source_availability: 'on_demand_only'
  };
}

/** HTML-data escaping is mandatory even in application/json script tags. */
export function escapeAdvisorReportJson(snapshot) {
  return JSON.stringify(snapshot)
    .replace(/</g, '\\u003c').replace(/>/g, '\\u003e')
    .replace(/&/g, '\\u0026')
    .replace(/\u2028/g, '\\u2028').replace(/\u2029/g, '\\u2029');
}

export function renderAdvisorHtmlReport(template, snapshot) {
  const placeholder = '__ADVISOR_REPORT_JSON_SNAPSHOT__';
  if (typeof template !== 'string' || template.split(placeholder).length !== 2)
    throw new Error('invalid_report_template_placeholder');
  if (snapshot?.schema !== 'advisor-reconciliation-report/v1')
    throw new Error('unsupported_report_schema');
  return template.replace(placeholder, escapeAdvisorReportJson(snapshot));
}

function ensureReportDirectory(root, workflowId) {
  const dir = path.dirname(ledgerPath(root, workflowId));
  const canonicalRoot = fs.realpathSync(root);
  const runtimeDir = path.resolve(root, '.agents', 'orchestration', 'runtime');
  const canonicalRuntime = fs.realpathSync(runtimeDir);
  if (canonicalRuntime !== path.join(canonicalRoot, '.agents', 'orchestration', 'runtime'))
    throw new Error('unsafe_report_runtime_directory');
  if (!fs.lstatSync(dir).isDirectory() || fs.lstatSync(dir).isSymbolicLink() ||
      fs.realpathSync(dir) !== path.join(canonicalRuntime, workflowId + '-evidence'))
    throw new Error('unsafe_report_evidence_directory');
  return dir;
}

/** Only verified, top-level workflow evidence files receive local links.
 * record_key is provenance, never a pathname. */
function withSafeEvidenceLinks(root, snapshot) {
  const dir = ensureReportDirectory(root, snapshot.workflow.id);
  const prefix = '.agents/orchestration/runtime/' + snapshot.workflow.id + '-evidence/';
  for (const concern of snapshot.concerns) {
    for (const evidence of concern.resolution?.evidence_refs || []) {
      if (typeof evidence.path !== 'string' || !evidence.path.startsWith(prefix)) continue;
      const filename = evidence.path.slice(prefix.length);
      if (!/^[A-Za-z0-9_.-]+$/.test(filename) || filename === '.' || filename === '..')
        continue;
      const file = path.join(dir, filename);
      try {
        if (!fs.lstatSync(file).isFile() || fs.lstatSync(file).isSymbolicLink() ||
            fs.realpathSync(file) !== file ||
            !/^[a-f0-9]{64}$/.test(evidence.sha256 || '') ||
            sha256(fs.readFileSync(file)) !== evidence.sha256) continue;
        evidence.local_href = encodeURIComponent(filename);
      } catch { /* unavailable link remains metadata only */ }
    }
  }
  return snapshot;
}

function writeLatestHtml(root, workflowId) {
  const dir = ensureReportDirectory(root, workflowId);
  const target = path.join(dir, 'advisor-reconciliation-report.html');
  const lock = target + '.lock';
  const pause = new Int32Array(new SharedArrayBuffer(4));
  let fd;
  for (let attempt = 0; attempt < 40; attempt++) {
    try { fd = fs.openSync(lock, 'wx', 0o600); break; }
    catch (error) {
      if (error.code !== 'EEXIST' || attempt === 39)
        throw new Error('report_lock_unavailable:' + error.code);
      Atomics.wait(pause, 0, 0, 25);
    }
  }
  try {
    // An older invocation must never render a stale in-memory ledger.
    for (let attempt = 0; attempt < 4; attempt++) {
      const ledgerFile = ledgerPath(root, workflowId);
      if (!fs.existsSync(ledgerFile)) throw new Error('report_ledger_missing');
      const raw = fs.readFileSync(ledgerFile);
      const persisted = loadLedger(root, workflowId);
      const runtime = loadWorkflowRuntime(root, workflowId);
      const snapshot = withSafeEvidenceLinks(root, buildAdvisorReportSnapshot(
        persisted, runtime, { ledger_sha256: sha256(raw) }));
      const template = fs.readFileSync(
        new URL('../templates/advisor-reconciliation-report.html', import.meta.url), 'utf8');
      const html = renderAdvisorHtmlReport(template, snapshot);
      const tmp = target + '.' + process.pid + '.' + Date.now() + '.' + attempt + '.tmp';
      try {
        fs.writeFileSync(tmp, html, { flag: 'wx', mode: 0o600 });
        // If persisted ledger moved while rendering, retry with the new one.
        if (sha256(fs.readFileSync(ledgerFile)) !== snapshot.source.ledger_sha256)
          continue;
        fs.renameSync(tmp, target);
        if (sha256(fs.readFileSync(ledgerFile)) === snapshot.source.ledger_sha256)
          return { report_ref: advisorReportRef(workflowId), report_status: 'written' };
      } finally {
        if (fs.existsSync(tmp)) fs.unlinkSync(tmp);
      }
    }
    throw new Error('report_ledger_changed_during_export');
  } finally {
    fs.closeSync(fd);
    fs.unlinkSync(lock);
  }
}

export function writeAdvisorReconciliationHtmlReport(root, ledgerOrWorkflowId) {
  const id = typeof ledgerOrWorkflowId === 'string'
    ? ledgerOrWorkflowId : ledgerOrWorkflowId?.workflow_id;
  advisorReportRef(id);
  return writeLatestHtml(path.resolve(root), id);
}

// Keep the public entrypoint compatible with existing call sites.
export const writeAdvisorReconciliationReport = writeAdvisorReconciliationHtmlReport;
