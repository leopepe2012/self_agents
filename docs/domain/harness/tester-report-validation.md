# Tester report validation

## Purpose

Project the canonical fenced PRE Markdown report before tester delivery publication. This is a restricted grammar, not a general YAML parser or proof that tests executed. The normative grammar is in [TESTING_CONTRACT](../../../.agents/orchestration/contracts/TESTING_CONTRACT.md#restricted-pre-report-grammar).

## Business rules and invariants

- Exactly one closed fenced pre_test_report mapping; preceding prose and context_preflight fences count toward document line numbers.
- Two-space top-level fields, nonblank single-line scalars, flat block-list mappings and empty lists are supported. Requirement/case IDs and evidence_refs use inline scalar lists. Comments and blank lines remain allowed.
- Reject flow mappings, nested item mappings/lists, block scalars, anchors/aliases/tags, duplicate keys and plain null except top-level manifest_ref. Never reinterpret malformed incident reports as acceptable YAML.
- A grammar refusal is `PRE report <field_path> at line <N>: <reason>`, for the first offending line in document order. Item indexes are zero-based; document lines are one-based and include prose and fences. BOM removal and CRLF normalization do not shift the line.
- Preseal validation stays before delivery revision/snapshot/state publication. Current-cycle identity, manifest coverage, failure classification and evidence checks continue through the existing validator, not a parallel acceptance path.

## Reasons and decisions

Original incident reports used unsupported structures and produced generic parser errors. Retaining the same constrained format with precise field/document locations makes refusals actionable without introducing a YAML dependency or weakening preseal ordering.

The offset-aware fence iterator is additive: existing fenced_parts consumers retain their original two-value output.

## Known pitfalls

- Quote text containing YAML punctuation. Plain null outside manifest_ref is invalid; omit absent optional fields instead. Nested execution_summary mappings are not flat observations.
- A second PRE block is refused at its opening fence; an unclosed PRE fence names the opening fence. Line numbers are not offsets within the selected YAML block.
- PRE ready means baseline readiness, not passing final behavior. Expected-red readiness and deferred assertions never satisfy final TESTING.

## Entry points

- `.agents/scripts/knowledge_stage_evidence.py`: pre_projection, yaml_scalar, yaml_ids, verify_pre_report, validate_tester_delivery.
- `.agents/scripts/check_knowledge_targets.py`: fenced_parts_with_offsets, fenced_parts, scalar, mapping_field, parse_fields.
- `.agents/scripts/tester_stage.py`: existing close preseal consumer (not changed here).
- `.agents/tests/test_pre_report_diagnostics.py` and `fixtures/pre_incident_n4/pre-test-report.md`: tester-owned diagnostics and original incident evidence.

## Not yet surveyed

General YAML support, final JSON report semantics beyond existing shared validation, installed runner behavior and unrelated historical report formats are outside this change. Final tester owns fresh incident close/no-publication and affected-caller checks.

## Change history

- Added original-document field/line diagnostics: [approved remediation plan](../../../.agents/plans/2026-11-29-local-owner-recovery-r3/implementation-plan.md).
