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

test("decorated numbered note uses short header, icons and bold labels", () => {
  const presentation = { summary: "Duplicate callback may charge twice", number: 1 };
  const note = formatFindingNote(concern, presentation);
  assert.match(note, /^### 1\. Duplicate callback may charge twice\n🎯 \*\*Target:\*\* /u);
  for (const label of ["🎯 **Target:** ", "⚠️ **Issue:** ", "🔎 **Evidence:** observed | ", "💥 **Impact:** ", "🛠️ **Action:** "]) {
    assert.ok(note.includes(label), label);
  }
  assert.deepEqual(parseFindingNote(note, "concern"), { ok: true, finding: concern, presentation });
});

test("multiple independently-numbered notes retain their own local indexes", () => {
  for (const number of [1, 2, 3]) {
    const presentation = { summary: "Finding summary", number };
    const note = formatFindingNote(concern, presentation);
    assert.equal(parseFindingNote(note, "concern").presentation.number, number);
    assert.ok(note.startsWith("### " + number + ". Finding summary\n"));
  }
});

test("unnumbered heading is supported when no reliable index exists", () => {
  const note = formatFindingNote(concern, { summary: "Check consumer behavior" });
  assert.ok(note.startsWith("### Check consumer behavior\n"));
  assert.deepEqual(parseFindingNote(note, "concern").presentation, {
    summary: "Check consumer behavior", number: null,
  });
});

test("decorated note works with CRLF and retains evidence basis and severity", () => {
  const item = { ...concern, evidence: { basis: "inferred", detail: "Caller may reuse changed signature." } };
  const note = formatFindingNote(item, { summary: "Check potential caller impact", number: 2 }).replace(/\n/g, "\r\n");
  assert.deepEqual(parseFindingNote(note, "blocker"), {
    ok: true,
    finding: { ...item, severity: "blocker" },
    presentation: { summary: "Check potential caller impact", number: 2 },
  });
});

test("decorated formatter rejects missing or malformed presentation values", () => {
  const invalid = [
    { number: 1 }, { summary: "" }, { summary: " hi" }, { summary: "hi " },
    { summary: "bad\nline" }, { summary: "X".repeat(81) },
    { summary: "bad", number: 0 }, { summary: "bad", number: 100 },
    { summary: "bad", number: 1.5 }, { summary: "bad", number: "2" },
    { summary: "bad", event_id: "synthetic" },
  ];
  for (const presentation of invalid) {
    assert.throws(() => formatFindingNote(concern, presentation), { name: "TypeError" });
  }
  assert.throws(() => formatFindingNote(concern, null), { name: "TypeError" });
  assert.throws(() => formatFindingNote(concern, []), { name: "TypeError" });
});

test("decorated parser rejects tampered prefixes, numbers, headings and excessive summaries", () => {
  const note = formatFindingNote(concern, { summary: "Example summary", number: 1 });
  const bad = [
    note.replace("### 1. ", "## 1. "),
    note.replace("### 1. ", "### 0. "),
    note.replace("### 1. ", "### 01. "),
    note.replace("### 1. ", "### 100. "),
    note.replace("### 1. Example summary", "### 1. " + "X".repeat(81)),
    note.replace("🎯 **Target:** ", "🎯 Target: "),
    note.replace("⚠️ **Issue:** ", "🚫 **Issue:** "),
    note.replace("🔎 **Evidence:** ", "🔎 **Source:** "),
    note.replace("💥 **Impact:** ", "**Impact:** "),
    note.replace("🛠️ **Action:** ", "🛠️ **Action**: "),
    note + "\nFooter",
    note.replace("\n", "\n\n"),
  ];
  for (const candidate of bad) {
    assert.equal(parseFindingNote(candidate, "concern").ok, false, candidate.slice(0, 100));
  }
});

test("legacy five-field notes retain byte-compatible format and parse shape", () => {
  const legacy = formatFindingNote(concern);
  assert.equal(legacy.split("\n").length, 5);
  assert.equal(legacy.split("\n")[0], "Target: " + concern.target);
  assert.deepEqual(parseFindingNote(legacy, "concern"), { ok: true, finding: concern });
});

test("WATCHDOG guidance specifies the same fixed decorated prefixes as formatter", () => {
  const watchdog = readFileSync(new URL("../../WATCHDOG.yml", import.meta.url), "utf8");
  assert.ok(watchdog.includes("### 1. <short summary of the finding>"));
  for (const prefix of ["🎯 **Target:**", "⚠️ **Issue:**", "🔎 **Evidence:**", "💥 **Impact:**", "🛠️ **Action:**"]) {
    assert.ok(watchdog.includes(prefix));
  }
});
