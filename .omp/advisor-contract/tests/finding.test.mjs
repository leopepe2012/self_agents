import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { validateFinding, formatFindingNote, parseFindingNote } from "../lib/finding.mjs";

const concern = {
  schema_version: 1,
  severity: "concern",
  target: "src/payment/PaymentService.java#confirmPayment",
  issue: "Duplicate callback guard appears after a side effect.",
  evidence: { basis: "observed", detail: "PaymentService.java:112 invokes charge before duplicate-check." },
  impact: "Repeated callbacks may trigger duplicate charges.",
  action: "Verify ordering and add a targeted idempotency test.",
};

test("valid concern formats and parses without changing native severity", () => {
  const note = formatFindingNote(concern);
  assert.deepEqual(parseFindingNote(note, "concern"), { ok: true, finding: concern });
  assert.match(note, /^Target: /);
  assert.doesNotMatch(note, /schema_version/);
});

test("nit and blocker are accepted as native severities", () => {
  for (const severity of ["nit", "blocker"]) {
    assert.deepEqual(parseFindingNote(formatFindingNote({ ...concern, severity }), severity).finding.severity, severity);
  }
});

test("legacy text is not misrepresented as structured", () => {
  assert.deepEqual(parseFindingNote("Check idempotency.", "concern"), { ok: false, code: "UNSTRUCTURED_NOTE" });
});

test("reject missing, unsupported and dishonest synthetic structure", () => {
  assert.equal(validateFinding({ ...concern, severity: "urgent" }).ok, false);
  assert.equal(validateFinding({ ...concern, impact: "" }).ok, false);
  assert.equal(validateFinding({ ...concern, evidence: { basis: "certain", detail: "x" } }).ok, false);
  assert.equal(validateFinding({ ...concern, event_id: "invented" }).ok, false);
  assert.equal(validateFinding({ ...concern, issue: "line1\nline2" }).ok, false);
});

test("strict note parser rejects invalid field order and evidence", () => {
  const note = formatFindingNote(concern);
  assert.equal(parseFindingNote(note.replace("Target: ", "Subject: "), "concern").ok, false);
  assert.equal(parseFindingNote(note.replace("observed |", "definite |"), "concern").ok, false);
});

test("unverified evidence remains explicitly unverified", () => {
  const item = { ...concern, evidence: { basis: "unverified", detail: "No available source confirms current implementation behavior." } };
  const parsed = parseFindingNote(formatFindingNote(item), "concern");
  assert.equal(parsed.finding.evidence.basis, "unverified");
});

test("invalid secret-like note is not echoed in validation errors", () => {
  const invalid = { ...concern, issue: "example-secret=" + "X".repeat(500) };
  const result = validateFinding(invalid);
  assert.equal(result.ok, false);
  assert.doesNotMatch(JSON.stringify(result.errors), /example-secret/);
});

// Parity fixtures guard the portable schema and zero-dependency JS validator.
const schema = JSON.parse(readFileSync(new URL("../schemas/advisor-finding.v1.schema.json", import.meta.url), "utf8"));
const propertySchema = schema.properties;
const schemaStringAccepts = (value, spec) =>
  typeof value === "string" && [...value].length >= spec.minLength &&
  [...value].length <= spec.maxLength && new RegExp(spec.pattern, "u").test(value);

test("schema and runtime field constraints agree on Unicode, whitespace and control fixtures", () => {
  for (const field of ["target", "issue", "impact", "action", "detail"]) {
    const spec = field === "detail" ? propertySchema.evidence.properties.detail : propertySchema[field];
    for (const value of [
      "X", "A B", "🧪 test", "X".repeat(spec.maxLength),
      "🧪".repeat(spec.maxLength), "X".repeat(spec.maxLength + 1),
      "🧪".repeat(spec.maxLength + 1), "", " ", " padded", "padded ",
      "\tTab", "carriage\rreturn", "line\nfeed", "bad\u0000null", "bad\u007fdel",
      "\u00a0edge", "edge\u2003", "\ufeffedge", "X\u0085Y", "内文",
    ]) {
      const finding = field === "detail"
        ? { ...concern, evidence: { ...concern.evidence, detail: value } }
        : { ...concern, [field]: value };
      assert.equal(validateFinding(finding).ok, schemaStringAccepts(value, spec), field + ": " + JSON.stringify(value.slice(0, 30)));
    }
  }
});

test("field lengths are bounded by Unicode code points, not UTF-16 units", () => {
  const max = "🧪".repeat(240);
  assert.equal(validateFinding({ ...concern, target: max }).ok, true);
  assert.equal(validateFinding({ ...concern, target: max + "!" }).ok, false);
  const note = formatFindingNote({ ...concern, target: max });
  assert.equal(parseFindingNote(note, "concern").finding.target, max);
});

test("parser accepts CRLF, preserves severity and rejects extra or duplicated fields", () => {
  const note = formatFindingNote(concern);
  assert.deepEqual(parseFindingNote(note.replace(/\n/g, "\r\n"), "concern"), { ok: true, finding: concern });
  const badNotes = [
    note + "\nUnexpected: value",
    note + "\nTarget: duplicate",
    note.replace("Issue: ", "Target: "),
    note.replace("observed | ", "observed : "),
    note.replace("Impact: ", "Impact:  "),
    note.replace("Evidence: observed | ", "Evidence: observed "),
    note.replace("Action: ", "Action:  "),
    note.replace("Action: ", "Action: \u007f"),
    note.replace("\n", "\r"),
    note.replace("Target: ", "Target:"),
  ];
  for (const candidate of badNotes) assert.equal(parseFindingNote(candidate, "concern").ok, false);
});

test("parser caps oversized notes and does not echo raw content on rejection", () => {
  const secret = "SECRET-EXAMPLE-";
  const parsed = parseFindingNote(secret + "X".repeat(2500), "blocker");
  assert.deepEqual(parsed, { ok: false, code: "INVALID_NOTE" });
  assert.doesNotMatch(JSON.stringify(parsed), /SECRET-EXAMPLE/);
});

test("strict structure rejects unknown fields and does not synthesize runtime provenance", () => {
  const extra = { ...concern, delivery_status: "acked" };
  assert.equal(validateFinding(extra).ok, false);
  assert.equal(validateFinding({ ...concern, evidence: { ...concern.evidence, receipt: "r1" } }).ok, false);
  const parsed = parseFindingNote(formatFindingNote(concern), "concern");
  assert.deepEqual(Object.keys(parsed.finding).sort(), ["schema_version", "severity", "target", "issue", "evidence", "impact", "action"].sort());
});

test("invalid metadata severity is not inferred from note body", () => {
  const note = formatFindingNote(concern);
  assert.equal(parseFindingNote(note, "unknown").ok, false);
  assert.equal(parseFindingNote(note).finding.severity, "nit"); // only native omitted severity
});
