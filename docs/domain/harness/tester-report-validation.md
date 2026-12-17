# Tester report validation

## Purpose

Validate canonical fenced PRE Markdown and final JSON report evidence before tester delivery publication. PRE uses a restricted grammar, not a general YAML parser or proof that tests executed. The normative grammar is in [TESTING_CONTRACT](../../../.agents/orchestration/contracts/TESTING_CONTRACT.md#restricted-pre-report-grammar).

## Business rules and invariants

- Exactly one closed fenced pre_test_report mapping; preceding prose and context_preflight fences count toward document line numbers.
- Two-space top-level fields, nonblank single-line scalars, flat block-list mappings and empty lists are supported. Requirement/case IDs and evidence_refs use inline scalar lists. Comments and blank lines remain allowed.
- Reject flow mappings, nested item mappings/lists, block scalars, anchors/aliases/tags, duplicate keys and plain null except top-level manifest_ref. Never reinterpret malformed incident reports as acceptable YAML.
- A grammar refusal is `PRE report <field_path> at line <N>: <reason>`, for the first offending line in document order. Item indexes are zero-based; document lines are one-based and include prose and fences. BOM removal and CRLF normalization do not shift the line.
- Preseal validation stays before delivery revision/snapshot/state publication. Current-cycle identity, manifest coverage, failure classification and evidence checks continue through the existing validator, not a parallel acceptance path.
- Every `not_executed` observation needs a stated nonblank readiness-exception reason. This semantic refusal names `pre_test_report.observations[<i>].reason` without a grammar line number.
- Final failure file/artifact/stack-trace refs are exact paths. C0/DEL identifies the field/index and `U+XXXX`; nonexistent `file:line[:column]` with an existing regular file prefix is refused. Cite locations in probable cause or log excerpt, never trim a ref.
- Harness-only correction retains original snapshots and facts, limits writes to the canonical report/manifest artifacts, and keeps the original cycle token. Outstanding or held correction blocks close; settled correction must pass the same delivery validator. It never permits executing tests or inventing evidence.

- Delivery sealing and correction eligibility share `tester_report_evidence_paths`. It collects PRE observation and non-null blocker evidence; final case evidence, origin evidence, failure stack-trace/file/artifact refs. The manifest is pinned separately; report dependency pointers are resolved in sorted order and rechecked before seal CAS. `tester_cycle_bindings` projects current-cycle identity only. Typed declarations do not grant runtime reuse. Require ordinary same-instance freshness.
- Correction may classify original evidence as certainly unpinnable only when the exact required raw ref is non-POSIX or demonstrably absent. An unsafe/unreadable, reappeared or otherwise unproved ref stays uncertain; correction cannot fabricate a replacement. Mechanical normalization must preserve original facts and pass the existing delivery validator.

- S keeps raw tester results (`failed`, `blocked`, missing) in state; `tests_passed` is an effective routing edge only when every remaining requirement passes and a current real POST execution exists. `baseline_ready` still needs the actual PRE report and manifest. Never synthesize a passing payload or receipt.
- S also retains an unsealed failed POST report (`retain_preseal_failure`, action `inspect_s_correction`) for original-role correction, with the same cycle, plan and token pins as PRE. A sealed report is corrected only as an immutable `tester-delivery/v2` successor that links the committed correction and reproduces the sealed facts; it is not a new execution or cycle.

## Reasons and decisions

Original incident reports used unsupported structures and produced generic parser errors. Retaining the same constrained format with precise field/document locations makes refusals actionable without introducing a YAML dependency or weakening preseal ordering.

The offset-aware fence iterator is additive: existing fenced_parts consumers retain their original two-value output.

## Known pitfalls

- Quote text containing YAML punctuation. Plain null outside manifest_ref is invalid; omit absent optional fields instead. Nested execution_summary mappings are not flat observations.
- A second PRE block is refused at its opening fence; an unclosed PRE fence names the opening fence. Line numbers are not offsets within the selected YAML block.
- PRE ready means baseline readiness, not passing final behavior. Expected-red readiness and deferred assertions never satisfy final TESTING.

## Entry points

- `.agents/scripts/knowledge_stage_evidence.py`: pre_projection, yaml_scalar, yaml_ids, verify_pre_report, verify_final_report, tester_report_evidence_paths, validate_tester_delivery.
- `.agents/scripts/check_knowledge_targets.py`: fenced_parts_with_offsets, fenced_parts, scalar, mapping_field, parse_fields.
- `.agents/scripts/tester_stage.py`: close preseal consumer and outstanding-correction barrier.
- `.agents/scripts/knowledge_delivery_revision.py` and `knowledge_return_correction.py`: S sealed successor links and POST preseal retention.
- `.agents/tests/test_pre_report_diagnostics.py` and `fixtures/pre_incident_n4/pre-test-report.md`: tester-owned diagnostics and original incident evidence.

## Not yet surveyed

General YAML support, installed runner behavior and unrelated historical report formats are outside this change. Final tester owns fresh close/no-publication, exact-ref and correction acceptance checks. Harness correction remains staged with enrollment off; installed acceptance and default activation are separate approvals.

Source-delta review at [`3d12569`](https://github.com/chiendao1808/self_agents/blob/3d12569c9918861fec68c4692475c36cda099a18/docs/domain/index.md): static review of changes to the indexed sources since the previous substantive document commit; no installed acceptance, test pass or release approval is inferred.

## Change history

- [Kept S sealed delivery and removed cross-instance reuse authority](../../../.agents/plans/2026-12-16-retire-b-f/).

- Added S raw-versus-effective results and sealed/preseal correction: [approved slice-3 plan](../../../.agents/plans/2026-12-12-flexible-guards/slice-3/implementation-plan.md).

- Added original-document field/line diagnostics: [approved remediation plan](https://github.com/chiendao1808/self_agents/blob/6ad38713aa0227d74fcfd3bbcfd22d4c380c5841/.agents/plans/2026-11-29-local-owner-recovery-r3/implementation-plan.md).

- Added exact final refs, stated PRE readiness exceptions and the harness pre-delivery correction close barrier: [approved harness plan](https://github.com/chiendao1808/self_agents/blob/5f450355a524fa38ec27f15dbbf7fe57792ecd81/.agents/plans/2026-12-01-harness-runtime-blockers/implementation-plan.md).
