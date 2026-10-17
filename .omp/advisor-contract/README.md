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
Pass `finding.severity` as the native severity and `formatFindingNote(finding)` as the note.

```text
Target: <file, symbol, test, artifact, or decision>
Issue: <specific problem or assumption>
Evidence: observed | <direct evidence>
Impact: <material consequence>
Action: <smallest useful owner action>
```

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

Fields are single trimmed lines bounded by Unicode code-point length. The parser also
limits the total rendered note to 2,200 code points (defense in depth); a valid
formatted note built from the field limits is shorter.

WATCHDOG instructions are **prompt-level guidance**, not runtime enforcement.
This contract does not intercept `advise`, guarantee receipt/ACK, alter model routing,
or change workflow ownership and transitions.

AC-01/02/03: content contract and tests. AC-04: WATCHDOG guidance.
AC-05: live OMP conformance testing. Deferred AC-06: runtime transport only after
host lifecycle capabilities are independently verified.
