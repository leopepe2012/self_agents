# Advisor Finding v1 — Content Contract

A deterministic, dependency-free content contract for OMP's native advisor notes.
This directory is **not an OMP runtime extension** and is not automatically invoked when native advice is emitted.

## Files

- `schemas/advisor-finding.v1.schema.json`: portable JSON Schema Draft 2020-12, without transport metadata.
- `lib/finding.mjs`: pure `validateFinding`, `formatFindingNote` and `parseFindingNote`.
- `tests/finding.test.mjs`: dependency-free Node tests.

Run from the repository root:

```bash
node --test .omp/advisor-contract/tests/*.test.mjs
```

## Native OMP usage

Native `advise` accepts `{ severity, note }`, **not** a structured `finding` argument.
Pass `finding.severity` as native severity; the rendered note carries only
presentation and content, never an inferred severity or delivery confirmation.

### Preferred readable Markdown note

Each note gets one short summary heading. If a reliable position within the
**current advisor update** exists, number findings consecutively `1.`, `2.`, `3.`.
If the sequence cannot be reliably established, **omit the number** rather than
inventing a global counter. Notes remain independent native `advise` calls.

```md
### 1. Duplicate callback may charge twice
🎯 **Target:** src/payment/PaymentService.java#confirmPayment
⚠️ **Issue:** Duplicate callback guard runs after side effects.
🔎 **Evidence:** observed | PaymentService.java:112 charges before duplicate check.
💥 **Impact:** Repeated callbacks may trigger duplicate charges.
🛠️ **Action:** Verify ordering and add a targeted idempotency test.
```

For programmatic rendering, supply presentation separately from the unchanged
Advisor Finding v1 data contract:

```js
const note = formatFindingNote(finding, {
  summary: "Duplicate callback may charge twice", // max 80 Unicode code points
  number: 1, // optional; only when a reliable local number is known (1..99)
});
const request = { severity: finding.severity, note };
```

The decorated parser returns `{ ok: true, finding, presentation: { summary, number } }`;
for unnumbered headings, `number` is `null`.
Presentation does **not** become an extra JSON Schema field or an event identity.

**Compatibility:** `formatFindingNote(finding)` without a presentation still
produces the original five-line note. `parseFindingNote` accepts both that legacy
form and the exact new five-field decorated form. Arbitrary freeform notes remain
unstructured, not silently converted.

Evidence basis is `observed`, `inferred`, or `unverified`. Severity is separately `nit`,
`concern`, or `blocker` and must not be derived from note body. Emit at most one finding
per note; no advice is needed if there is no actionable issue.

The parser accepts CRLF, but it does not repair malformed notes, verify factual claims,
or invent event IDs, reviewer identity, delivery/ACK, or runtime provenance.
Its default `nit` severity is valid only when native severity is known to have been omitted.
An adapter unable to capture severity must retain uncertainty, never silently default it.

Freeform/legacy advice must remain available via native delivery even when parsing fails.
This parser is not a delivery gate.

## Constraints and rollout

Content fields and headings are single trimmed lines bounded by Unicode code-point length.
The parser limits the complete note to 2,200 code points (defense in depth).
The five icons and bold labels are fixed prefixes for machine-readable output;
Markdown rendering itself depends on the native OMP UI.

WATCHDOG instructions are **prompt-level guidance**, not runtime enforcement.
This contract does not intercept `advise`, guarantee receipt/ACK, alter model routing,
or change workflow ownership and transitions.

AC-01/02/03: content contract and tests. AC-04: WATCHDOG guidance.
AC-05: live OMP conformance testing. Deferred AC-06: runtime transport only after
host lifecycle capabilities are independently verified.
