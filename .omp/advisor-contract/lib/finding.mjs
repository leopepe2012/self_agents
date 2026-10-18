/**
 * Pure Advisor Finding v1 formatter/parser/validator.
 * No OMP runtime hooks, SDK/provider calls, persistence, or delivery claims.
 * Native OMP advise keeps separate { severity, note } arguments.
 */
const FIELDS = ["Target", "Issue", "Evidence", "Impact", "Action"];
const DECORATED_PREFIXES = ["🎯 **Target:** ", "⚠️ **Issue:** ", "🔎 **Evidence:** ", "💥 **Impact:** ", "🛠️ **Action:** "];
const MAX_SUMMARY_LENGTH = 80;
const MAX_NOTE_NUMBER = 99;
const BOUNDS = { target: 240, issue: 360, evidenceDetail: 480, impact: 360, action: 360 };
const SEVERITIES = new Set(["nit", "concern", "blocker"]);
const BASES = new Set(["observed", "inferred", "unverified"]);
const MAX_NOTE_LENGTH = 2200;

// Matches the portable schema's exact edge and control character restrictions.
const SINGLE_LINE_PATTERN = /^[^ \u00a0\u1680\u2000-\u200a\u2028\u2029\u202f\u205f\u3000\ufeff\u0000-\u001f\u007f](?:[^\u0000-\u001f\u007f]*[^ \u00a0\u1680\u2000-\u200a\u2028\u2029\u202f\u205f\u3000\ufeff\u0000-\u001f\u007f])?$/u;
const codePoints = (value) => [...value].length;

function singleLine(value, limit) {
  return typeof value === "string" && codePoints(value) > 0 &&
    codePoints(value) <= limit && SINGLE_LINE_PATTERN.test(value);
}

export function validateFinding(finding) {
  const errors = [];
  if (!finding || typeof finding !== "object" || Array.isArray(finding)) {
    return { ok: false, errors: ["INVALID_OBJECT"] };
  }
  const allowed = new Set(["schema_version", "severity", "target", "issue", "evidence", "impact", "action"]);
  for (const name of Object.keys(finding)) {
    if (!allowed.has(name)) errors.push("UNKNOWN_FIELD:" + name);
  }
  if (finding.schema_version !== 1) errors.push("SCHEMA_VERSION");
  if (!SEVERITIES.has(finding.severity)) errors.push("SEVERITY");
  for (const key of ["target", "issue", "impact", "action"]) {
    if (!singleLine(finding[key], BOUNDS[key])) errors.push("INVALID_" + key.toUpperCase());
  }
  const ev = finding.evidence;
  if (!ev || typeof ev !== "object" || Array.isArray(ev)) {
    errors.push("EVIDENCE_OBJECT");
  } else {
    for (const name of Object.keys(ev)) {
      if (!["basis", "detail"].includes(name)) errors.push("UNKNOWN_EVIDENCE_FIELD:" + name);
    }
    if (!BASES.has(ev.basis)) errors.push("EVIDENCE_BASIS");
    if (!singleLine(ev.detail, BOUNDS.evidenceDetail)) errors.push("EVIDENCE_DETAIL");
  }
  return { ok: errors.length === 0, errors };
}

/**
 * Render a note; pass finding.severity independently to native advise.
 * With { summary, number? }, emit decorated Markdown note format.
 * With no presentation, preserve the five-line legacy v1 output.
 * Numbering is explicitly supplied by the caller, never guessed.
 */
export function formatFindingNote(finding, presentation = {}) {
  const result = validateFinding(finding);
  if (!result.ok) throw new TypeError("Invalid advisor finding: " + result.errors.join(", "));
  if (!presentation || typeof presentation !== "object" || Array.isArray(presentation)) {
    throw new TypeError("Presentation must be an object");
  }
  const keys = Object.keys(presentation);
  if (keys.some((key) => !["summary", "number"].includes(key))) {
    throw new TypeError("Unsupported presentation field");
  }
  const { summary, number } = presentation;
  const decorated = summary !== undefined;
  if (!decorated && number !== undefined) throw new TypeError("Number requires a summary");
  if (decorated && !singleLine(summary, MAX_SUMMARY_LENGTH)) {
    throw new TypeError("Summary must be a nonempty, single-line string of at most 80 code points");
  }
  if (number !== undefined && (!Number.isSafeInteger(number) || number < 1 || number > MAX_NOTE_NUMBER)) {
    throw new TypeError("Number must be an integer between 1 and 99");
  }

  const contents = [
    finding.target,
    finding.issue,
    finding.evidence.basis + " | " + finding.evidence.detail,
    finding.impact,
    finding.action,
  ];
  const lines = decorated
    ? [ "### " + (number === undefined ? "" : number + ". ") + summary,
        ...contents.map((value, i) => DECORATED_PREFIXES[i] + value) ]
    : contents.map((value, i) => FIELDS[i] + ": " + value);
  const note = lines.join("\n");
  if (codePoints(note) > MAX_NOTE_LENGTH) throw new RangeError("Advisor note exceeds size bound");
  return note;
}

/** Strict structural parser, not claim correctness or delivery confirmation.
 * A missing severity means native advise omitted severity (default nit).
 * Future transports must not omit this argument merely because capture failed.
 */
export function parseFindingNote(note, severity = "nit") {
  if (typeof note !== "string" || codePoints(note) > MAX_NOTE_LENGTH) {
    return { ok: false, code: "INVALID_NOTE" };
  }
  const lines = note.replace(/\r\n/g, "\n").split("\n");
  const decorated = lines.length === FIELDS.length + 1;
  if (!decorated && lines.length !== FIELDS.length) {
    return { ok: false, code: "UNSTRUCTURED_NOTE" };
  }

  let presentation;
  if (decorated) {
    const header = /^### (?:(\d{1,2})\. )?(.+)$/u.exec(lines[0]);
    if (!header || !singleLine(header[2], MAX_SUMMARY_LENGTH)) {
      return { ok: false, code: "INVALID_HEADER" };
    }
    const numberText = header[1];
    // Reject numeric-looking headings that exceed the supported 1..99 range.
    // Otherwise "### 100. ..." could be parsed as an unnumbered summary.
    if (/^### \d+\. /u.test(lines[0]) && numberText === undefined) {
      return { ok: false, code: "INVALID_HEADER" };
    }
    if (numberText !== undefined && !/^[1-9]\d?$/u.test(numberText)) {
      return { ok: false, code: "INVALID_HEADER" };
    }
    presentation = {
      summary: header[2],
      number: numberText === undefined ? null : Number(numberText),
    };
  }

  const values = {};
  for (let i = 0; i < FIELDS.length; i++) {
    const prefix = decorated ? DECORATED_PREFIXES[i] : FIELDS[i] + ": ";
    const line = lines[i + (decorated ? 1 : 0)];
    if (!line.startsWith(prefix)) return { ok: false, code: "UNSTRUCTURED_NOTE" };
    values[FIELDS[i]] = line.slice(prefix.length);
  }
  const match = /^(observed|inferred|unverified) \| (.+)$/u.exec(values.Evidence);
  if (!match) return { ok: false, code: "INVALID_EVIDENCE_FORMAT" };
  const finding = {
    schema_version: 1,
    severity,
    target: values.Target,
    issue: values.Issue,
    evidence: { basis: match[1], detail: match[2] },
    impact: values.Impact,
    action: values.Action,
  };
  const validation = validateFinding(finding);
  if (!validation.ok) return { ok: false, code: "INVALID_FINDING", errors: validation.errors };
  return decorated ? { ok: true, finding, presentation } : { ok: true, finding };
}
