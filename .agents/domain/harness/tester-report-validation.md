# Tester report validation

## Purpose

Validate canonical fenced PRE Markdown and final JSON report evidence before tester delivery publication. PRE uses a restricted grammar, not a general YAML parser or proof that tests executed. The normative grammar is in [TESTING_CONTRACT](../../../.agents/orchestration/contracts/TESTING_CONTRACT.md#restricted-pre-report-grammar).

## Business rules and invariants

- Exactly one closed fenced pre_test_report mapping; preceding prose and context_preflight fences count toward document line numbers.
- Two-space top-level fields, nonblank single-line scalars, flat block-list mappings and empty lists are supported. Requirement/case IDs and evidence_refs use inline scalar lists. Comments and blank lines remain allowed.
- Reject flow mappings, nested item mappings/lists, block scalars, anchors/aliases/tags, duplicate keys and plain null except top-level manifest_ref. Never reinterpret malformed incident reports as acceptable YAML.
- A grammar refusal is `PRE report <field_path> at line <N>: <reason>`, for the first offending line in document order. Item indexes are zero-based; document lines are one-based and include prose and fences. BOM removal and CRLF normalization do not shift the line.
- Validation stays before the seal and the state publication. Core keeps no copy of a report: a refused close leaves state, claim and cycle unchanged, and a later cycle overwrites the slot. Current-cycle identity, manifest coverage, failure classification and evidence checks continue through the existing validator, not a parallel acceptance path.
- Every `not_executed` observation needs a stated nonblank readiness-exception reason. This semantic refusal names `pre_test_report.observations[<i>].reason` without a grammar line number.
- Final failure file/artifact/stack-trace refs are exact paths. C0/DEL identifies the field/index and `U+XXXX`; nonexistent `file:line[:column]` with an existing regular file prefix is refused. Cite locations in probable cause or log excerpt, never trim a ref.
- `check_dispatch_return.py` compares the decoded PRE `cycle_token`, so plain, single- and double-quoted spellings with an optional separated comment are one token. A missing, conflicting or malformed value in any matching fence never delivers, even beside a valid one. It judges liveness only; close still applies the full grammar. JSON report and sidecar tokens compare as strings.
- There is no tester return correction. A malformed or unsupported report is refused at close and keeps the original cycle token; a substituted cycle token never delivers. Never edit, execute tests for or invent evidence in a refused report.

- Delivery sealing uses `tester_report_evidence_paths`. It collects PRE observation and non-null blocker evidence; final case evidence and failure stack-trace/file/artifact refs. The manifest is pinned separately; report dependency pointers are resolved in sorted order and rechecked before seal CAS. `tester_cycle_bindings` projects current-cycle identity only. Typed declarations grant no runtime binding.
- Every final plan decision must be `execute`. A passed or failed case needs `evidence_mode: executed` with evidence refs; a case that could not run may omit the mode. The label does not prove that the command ran.
- `baseline_ready` needs the actual PRE report and manifest; `tests_passed` needs a current real POST execution. Never synthesize a passing payload or receipt.

## Reasons and decisions

Original incident reports used unsupported structures and produced generic parser errors. Retaining the same constrained format with precise field/document locations makes refusals actionable without introducing a YAML dependency or weakening preseal ordering.

The offset-aware fence iterator is additive: existing fenced_parts consumers retain their original two-value output.

The checker reuses the report's own scalar decoder. A second token grammar once kept the quotes and cost a valid report its attempt.

## Known pitfalls

- Quote text containing YAML punctuation. Plain null outside manifest_ref is invalid; omit absent optional fields instead. Nested execution_summary mappings are not flat observations.
- A second PRE block is refused at its opening fence; an unclosed PRE fence names the opening fence. Line numbers are not offsets within the selected YAML block.
- Never match a token by prefix or pattern: a cut-off value such as `tok-2 junk` would then deliver.
- PRE ready means baseline readiness, not passing final behavior. Expected-red readiness and deferred assertions never satisfy final TESTING.

## Entry points

- `.agents/scripts/knowledge_stage_evidence.py`: pre_projection, yaml_scalar, yaml_ids, verify_pre_report, verify_final_report, tester_report_evidence_paths, validate_tester_delivery.
- `.agents/scripts/check_knowledge_targets.py`: fenced_parts_with_offsets, fenced_parts, scalar, mapping_field, parse_fields.
- `.agents/scripts/tester_stage.py`: validation and cycle-token check at close, before the seal.
- `.agents/scripts/check_dispatch_return.py`: extract_pre_report_token, compute_verdict.
- `.agents/tests/test_pre_report_diagnostics.py` and `fixtures/pre_incident_n4/pre-test-report.md`: tester-owned diagnostics and original incident evidence.

## Not yet surveyed

General YAML support, installed runner behavior and unrelated historical report formats are outside this change. Final tester owns fresh close/no-publication and exact-ref checks; installed acceptance is a separate approval.

Source-delta review at [`3d12569`](https://github.com/chiendao1808/self_agents/commit/3d12569c9918861fec68c4692475c36cda099a18): static review of changes to the indexed sources since the previous substantive document commit; no installed acceptance, test pass or release approval is inferred.

## Change history

- [No copies of sealed or refused reports](../../plans/2026-12-26-guard-simplification-s6/).
- [Final cases accepted only as executed in the current cycle](../../plans/2026-12-26-guard-simplification-s5/).
- [Decoded cycle-token comparison](../../plans/2026-12-22-review-remediation/).

- [Retired Harness and S return correction and S raw-versus-effective results](../../plans/2026-12-20-sessionless-phase2/).

- [Kept S sealed delivery and removed cross-instance reuse authority](../../../.agents/plans/2026-12-16-retire-b-f/).

- Added S raw-versus-effective results and sealed/preseal correction: [approved slice-3 plan](../../../.agents/plans/2026-12-12-flexible-guards/slice-3/implementation-plan.md).

- Added original-document field/line diagnostics: [approved remediation plan](https://github.com/chiendao1808/self_agents/blob/6ad38713aa0227d74fcfd3bbcfd22d4c380c5841/.agents/plans/2026-11-29-local-owner-recovery-r3/implementation-plan.md).

- Added exact final refs, stated PRE readiness exceptions and the harness pre-delivery correction close barrier: [approved harness plan](https://github.com/chiendao1808/self_agents/blob/5f450355a524fa38ec27f15dbbf7fe57792ecd81/.agents/plans/2026-12-01-harness-runtime-blockers/implementation-plan.md).
