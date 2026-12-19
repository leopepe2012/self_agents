# Contract loading

## Purpose

The workflow validator checks whether the orchestration guide and its contracts point readers to the right
files. It also reports the raw bytes needed for six cold-read scenarios. It does not select a live workflow,
prove anyone read a file, or authorize a dispatch.

## Business rules and invariants

- `s_validation` counts the guide, RUNTIME and `RUNTIME_APPENDIX_S.md` once each. The S appendix
  replaces the two retired owners. Load it with RUNTIME before any attempt with an S pin, an explicit
  S request or a local `.s-rollout.local` control. This includes implicit `default` selection and
  attempts that stay unprofiled. Validation does not lift the shipped S creation hold.

- Register each required appendix under exactly one core. Keep it beside the core, with a single nonempty
  loading condition, one row in the guide's required-reading table and one whole-file link in its owner.
  A citation to a procedure in another contract is not an ownership declaration.
- Resolve relative links from their source. Keep historical section IDs when changing a heading. A fenced
  example or prose citation cannot supply a loading row. Do not copy long core text into the appendix.
- On success `cold_read_bytes` reports distinct files in scenario order. Totals count raw bytes, including
  line endings. Compare with fixed pre-split baselines, not the files in the current fixture. Growth and
  delivery-code headings warn; missing structural requirements fail.

## Reasons and decisions

Discovery alone misses a deleted final appendix. Compare the expected set with the direct siblings in both
directions. Count each file once per action, not once per reference: shrinking a core can increase cost if
the same action must still read its appendix. Whitespace normalization stops at prose paragraph boundaries
so that unrelated clauses cannot become a match.

## Known pitfalls

A working link does not establish that its condition covers every actor before use. Review ownership,
negative rules, evidence and recovery separately. An orchestrator-only appendix cannot replace a producer
instruction in the child's mandatory inputs. Byte counts are not token counts or evidence of session reuse.

## Entry points

- `.agents/orchestration/ORCHESTRATOR.md`, Required contract loading: authoritative action triggers.
- `.agents/scripts/validate_workflow_contracts.py`: `APPENDICES`, `validate_appendices`,
  `validate_contract_links` and `report_contract_costs`. Run with `--root` to select a fixture.
- `.agents/scripts/contract_fingerprints.py --json`: independent raw file identities and counts.
- `.agents/tests/test_contract_validators.py`: real-text and isolated mutation checks.

## Not yet surveyed

Other Markdown dialects, provider tokenization, installed runtime consumption and role-specific payload sizes
are outside this structural check.

## Change history

- [Load S guidance for the local trial](../../../.agents/plans/2026-12-17-s-default-local-trial/).

- [Consolidated the S loading condition and cold-read scenario](../../../.agents/plans/2026-12-16-retire-b-f/).

- [Contract loading validation and cold-read reporting](../../../.agents/plans/2026-12-15-contract-slimming/).
